"""文字/照片 → 热量估算。

提示词与估算优先级（nutrition label > printed weight > standard portion >
visual estimation）移植自 Chopstats（akiyamakunka/chopstats, MIT License），
保留其"证据优先"的推理顺序；本地食物表是我们的兜底，不依赖任何外部服务。
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

# ── 移植自 Chopstats shared/prompts/estimation_priority.txt 的核心顺序 ──
ESTIMATION_LADDER = """按以下证据优先级决定热量，最高优先：
1) 照片/文字里出现的营养成分表：直接读能量与宏量；注意每份克数与实际份数（kJ÷4.184=kcal）。
2) 印刷重量（净含量/小票/菜单标注的克数）：用该重量 × 标准食物密度，不要凭视觉推翻印刷值。
3) 标准份量（一碗/一个/一杯的常规重量）：按常见份量估算。
4) 视觉/经验估算：仅在前三条都没有时使用。
宁可给区间也不要编造精确值；不确定就在 note 里说明。"""

SYSTEM_PROMPT = f"""你是中文饮食热量估算器。用户在记录自己吃的东西，请估算热量。
{ESTIMATION_LADDER}
只输出 JSON，不要别的话：
{{"items":[{{"name":"食物名","qty":"1碗","kcal":230}}, ...],"total_kcal":230,"note":"可选一句依据"}}
规则：饮料也算食物；白水记 is_food=false（total_kcal=0）；估算区间取中位值；不要给医疗建议。"""

# ── 本地兜底表（每"标准份"的 kcal；无网络/无 key 时用）──
LOCAL_FOODS: list[tuple[str, int, str]] = [
    ("米饭", 230, "1碗"), ("面条", 280, "1碗"), ("馒头", 220, "1个"), ("包子", 240, "1个"),
    ("粥", 120, "1碗"), ("油条", 230, "1根"), ("煎饼", 350, "1个"), ("饺子", 40, "1个"),
    ("鸡蛋", 72, "1个"), ("鸡胸肉", 165, "100g"), ("鸡腿", 180, "1个"), ("牛肉", 220, "100g"),
    ("猪肉", 290, "100g"), ("鱼", 130, "100g"), ("虾", 100, "100g"), ("豆腐", 80, "100g"),
    ("牛奶", 155, "250ml"), ("豆浆", 90, "250ml"), ("酸奶", 130, "150g"), ("奶酪", 100, "25g"),
    ("苹果", 95, "1个"), ("香蕉", 105, "1根"), ("橙子", 62, "1个"), ("西瓜", 60, "200g"),
    ("全麦面包", 80, "1片"), ("面包", 90, "1片"), ("蛋糕", 300, "100g"), ("饼干", 50, "1片"),
    ("薯条", 320, "中份"), ("汉堡", 550, "1个"), ("披萨", 280, "1块"), ("炸鸡", 300, "1块"),
    ("麻辣烫", 700, "1份"), ("火锅", 900, "1人份"), ("炒饭", 550, "1份"), ("盖饭", 700, "1份"),
    ("沙拉", 150, "1份"), ("可乐", 140, "330ml"), ("奶茶", 400, "500ml"), ("咖啡", 10, "1杯"),
    ("拿铁", 190, "350ml"), ("啤酒", 150, "330ml"), ("坚果", 180, "30g"), ("巧克力", 250, "50g"),
]
_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _count_before(text: str, idx: int) -> int:
    """看食物名前是否带数量：2个、三个、两份…"""
    head = text[max(0, idx - 6):idx]
    m = re.search(r"(\d+|[一二两三四五六七八九十])\s*(个|碗|杯|片|份|根|块|只|串|瓶|罐|盒|袋)?\s*$", head)
    if not m:
        return 1
    tok = m.group(1)
    n = int(tok) if tok.isdigit() else _NUM.get(tok, 1)
    return n if 1 <= n <= 20 else 1


def estimate_local(text: str) -> dict:
    items, total = [], 0
    for name, kcal, unit in LOCAL_FOODS:
        for m in re.finditer(re.escape(name), text):
            n = _count_before(text, m.start())
            items.append({"name": name, "qty": f"{n}×{unit}", "kcal": kcal * n})
            total += kcal * n
            break  # 同一个食物只算一次（避免"鸡蛋炒鸡蛋"重复计）
    return {"items": items, "total_kcal": total, "source": "local_table",
            "note": "本地食物表估算，未调用模型" if items else "本地表里没匹配到，请手动填热量"}


def estimate_llm(text: str, base: str, key: str, model: str, timeout: float = 45) -> dict:
    body = {
        "model": model, "temperature": 0.2, "max_tokens": 2000,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": text}],
    }
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode())
    raw = _message_text(data)
    m = re.search(r"\{.*\}", raw, re.S)
    obj = json.loads(m.group(0) if m else raw)
    items = [it for it in (obj.get("items") or []) if isinstance(it, dict)]
    total = obj.get("total_kcal")
    if not isinstance(total, (int, float)):
        total = sum(float(it.get("kcal") or 0) for it in items)
    return {"items": items, "total_kcal": int(total), "source": "llm",
            "note": obj.get("note") or ""}


def estimate(text: str) -> dict:
    base = os.environ.get("MI_AI_BASE", "")
    key = os.environ.get("MI_AI_KEY", "")
    model = os.environ.get("MI_AI_MODEL", "deepseek-chat")
    if base and key:
        try:
            out = estimate_llm(text, base, key, model)
            if out["total_kcal"] > 0:
                return out
        except Exception as exc:  # 回落本地表
            out = estimate_local(text)
            out["note"] = f"模型调用失败（{type(exc).__name__}），已用本地表"
            return out
    return estimate_local(text)


# ──────────────────────────────────────────────────────────────
# 照片路径：视觉模型 + 剩菜识别
# 提示词移植自 Chopstats（MIT）：shared/prompts/food_detection_prompt.txt
#                              shared/prompts/leftover_prompt.txt
# ──────────────────────────────────────────────────────────────

PHOTO_PROMPT = f"""分析这张照片，判断里面是否是食物/一餐/饮料，并估算热量。

饮料也算食物：咖啡（含黑咖啡）、茶、拿铁、果汁、汽水、奶茶、蛋白粉、啤酒等都要记；
只有白水算 is_food=false。

"文字证据"也算一餐：外卖订单页、小票、营养成分表、点单确认页——按上面写的菜名与份数估算，
并在 meal_description 里注明来源（例如"外卖订单(美团)：黄焖鸡米饭、豆浆"）。

不要凭"图片里有食物"就编一餐。以下一律 is_food=false：菜单/广告/优惠券/餐厅列表、
食谱/美食文章/别人晒的饭、空购物车/已取消订单。宁可漏记，也不要凭空多一餐。

{ESTIMATION_LADDER}

只输出 JSON，不要别的话：
{{"is_food": true, "meal_description": "一句话描述", "items": [{{"name": "菜名", "qty": "1碗", "kcal": 230}}],
  "total_calories": 230, "confidence": 0.8,
  "nutrition_label": false, "note": "可选：依据一句话"}}
若不是食物，只输出：{{"is_food": false}}"""

LEFTOVER_PROMPT = """这张照片是"吃剩之后"的样子。这一餐之前已经记录为：

<<ORIGINAL_ANALYSIS>>

照片里还留着的是**没吃掉**的部分。

1. 先确认它确实是这餐的剩菜（同样的菜/容器/桌面）。如果是别的食物或不相关场景，返回 same_meal=false。
2. 对原始每一项估一个"还剩多少"的比例：0 = 全吃完，1 = 没动过。照片里看不到的那项按 0 算。
3. 再给整餐还剩多少的比例。

只输出 JSON：
{"same_meal": true, "confidence": 0.8, "leftover_fraction": 0.35,
 "items": [{"name": "原样的菜名", "left_fraction": 0.5}], "note": "一句话说明依据"}"""



def _message_text(data: dict) -> str:
    """推理模型会把内容放在 reasoning_content，content 可能为空；两者都兜。"""
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    for key in ("content", "reasoning_content"):
        v = msg.get(key)
        if isinstance(v, str) and v.strip():
            return v
        if isinstance(v, list):
            joined = "".join(seg.get("text", "") for seg in v if isinstance(seg, dict)).strip()
            if joined:
                return joined
    return ""

def _vision_cfg() -> tuple[str, str, str]:
    base = os.environ.get("MI_AI_BASE", "")
    key = os.environ.get("MI_AI_KEY", "")
    model = os.environ.get("MI_AI_VISION_MODEL", os.environ.get("MI_AI_MODEL", ""))
    return base, key, model


def _call_vision(system: str, user_text: str, image_b64: str, mime: str) -> dict:
    """OpenAI 兼容的视觉调用；MI_AI_VISION_STUB 可在无网络时返回假响应（测试用）。"""
    stub = os.environ.get("MI_AI_VISION_STUB")
    if stub:
        return json.loads(stub)
    base, key, model = _vision_cfg()
    if not (base and key and model):
        raise RuntimeError("no_vision_model")
    body = {
        "model": model, "temperature": 0.2, "max_tokens": 2500,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
            ]},
        ],
    }
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode())
    raw = _message_text(data)
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def analyze_photo(image_b64: str, mime: str = "image/jpeg",
                  recent_meals: list[dict] | None = None) -> dict:
    """返回 {is_food, items, total_kcal, leftover_of, adjustment_kcal, note}。"""
    if not image_b64:
        return {"ok": False, "error": "image_base64 为空"}
    base, key, model = _vision_cfg()
    if not os.environ.get("MI_AI_VISION_STUB") and not (base and key and model):
        return {"ok": False, "need_config": True,
                "error": "还没有配视觉模型。在 .env 里加 MI_AI_BASE/MI_AI_KEY/MI_AI_VISION_MODEL"
                         "（例如 通义 qwen-vl-plus、豆包、GLM-4V），或设 MI_AI_VISION_STUB 做离线演示。"}
    meals = recent_meals or []
    context = ""
    if meals:
        context = "\n\n最近的记录（如判断为剩菜，用序号指代）：\n" + "\n".join(
            f"{i + 1}. {m.get('ts')} {m.get('name')} {m.get('kcal')} kcal" for i, m in enumerate(meals[:5])
        )
    try:
        obj = _call_vision(PHOTO_PROMPT, "请分析这张照片。" + context, image_b64, mime)
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    if not obj.get("is_food"):
        return {"ok": True, "is_food": False, "note": "照片里没有可记录的食物（菜单/广告/未进食都不算）"}

    # 剩菜分支
    if obj.get("leftover_of") is not None and meals:
        idx = int(obj["leftover_of"]) - 1
        if 0 <= idx < len(meals):
            orig = meals[idx]
            frac = float(obj.get("leftover_fraction") or 0)
            frac = min(max(frac, 0.0), 1.0)
            adjustment = -int(round(float(orig.get("kcal") or 0) * frac))
            return {"ok": True, "is_food": True, "leftover_of": idx + 1,
                    "leftover_fraction": frac, "adjustment_kcal": adjustment,
                    "target_name": orig.get("name"), "target_kcal": orig.get("kcal"),
                    "note": obj.get("note") or f"剩了约 {int(frac * 100)}%，按比例扣减"}

    items = [it for it in (obj.get("items") or []) if isinstance(it, dict)]
    total = obj.get("total_calories")
    if not isinstance(total, (int, float)):
        total = sum(float(it.get("kcal") or 0) for it in items)
    return {"ok": True, "is_food": True, "items": items, "total_kcal": int(total),
            "description": obj.get("meal_description") or "", "confidence": obj.get("confidence"),
            "nutrition_label": bool(obj.get("nutrition_label")), "note": obj.get("note") or ""}
