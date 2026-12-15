#!/usr/bin/env python3
"""mi-sync MCP Server —— 把小米运动健康数据暴露给 Hermes Agent。

运行方式（stdio，由 Hermes 托管）：
    /vol6/1000/Docker/mi-sync/venv/bin/python /vol6/1000/Docker/mi-sync/mcp_server.py

环境变量（默认值已指向本机 mi-sync）：
    MI_SYNC_BASE   默认 http://127.0.0.1:47631
    MI_SYNC_TOKEN  默认从同目录 .env 读取

工具（只读 8 个 + 写入 3 个）：
    health_today / health_days / health_weights / health_workouts / health_sleep
    health_insight / health_sync / food_estimate
    log_meal / log_weight / intake_list
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, date
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent


def _dotenv() -> dict:
    d: dict[str, str] = {}
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
    return d


_DOTENV = _dotenv()
BASE = (os.environ.get("MI_SYNC_BASE") or _DOTENV.get("MI_SYNC_BASE")
        or "http://127.0.0.1:47631").rstrip("/")


def _token() -> str:
    return os.environ.get("MI_SYNC_TOKEN") or _DOTENV.get("MI_SYNC_TOKEN") or ""


def _req(path: str, payload: dict | None = None, timeout: int = 120) -> dict:
    url = BASE + path
    headers = {"X-Auth-Token": _token(), "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if payload is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)



# 小米手表/手环 sport-type 代码（miwear.watch.* MIoT spec）
SPORT_ZH = {
    1: "户外跑步", 2: "健走", 3: "室内跑步", 4: "登山", 6: "户外骑行", 7: "室内单车",
    8: "自由训练", 9: "泳池游泳", 10: "开放水域游泳", 11: "椭圆机", 12: "瑜伽",
    13: "划船机", 14: "跳绳", 15: "徒步", 300: "爬楼机", 301: "爬楼梯", 302: "踏步机",
    311: "体能训练", 313: "哑铃训练", 314: "杠铃训练", 324: "动感单车",
}
SPORT_EN = {"running": "跑步", "biking": "骑行", "stair_climbing_machine": "爬楼机",
            "strength_training": "力量训练"}


def _day_of(r: dict) -> str | None:
    """记录可能有 date，也可能只有 epoch_s —— 统一成 YYYY-MM-DD。"""
    d = r.get("date")
    if isinstance(d, str) and len(d) >= 10:
        return d[:10]
    ep = r.get("epoch_s") or r.get("start_epoch_s")
    if isinstance(ep, (int, float)):
        return datetime.fromtimestamp(ep).strftime("%Y-%m-%d")
    return None


def _sport_name(r: dict) -> str:
    if r.get("sport"):
        return SPORT_EN.get(r["sport"], r["sport"])
    code = r.get("source_sport_code")
    if isinstance(code, int) and code in SPORT_ZH:
        return SPORT_ZH[code]
    return f"运动#{code}（未映射）" if code is not None else "运动"

mcp = FastMCP(
    "mi-health",
    instructions=(
        "小米运动健康（Mi Fitness）个人数据。数据来自用户 NAS 上的 mi-sync："
        "体重、步数、卡路里、睡眠、心率、血氧、压力、运动记录、饮食摄入，以及 AI 周报。"
        "回答前先调 health_today / health_days 拿真实数字，不要凭印象。"
        "数据是用户本人自用的，只读为主；log_meal / log_weight 会真正写入他的记录。"
    ),
)


# ───────────────────────── 只读 ─────────────────────────

@mcp.tool()
def health_today() -> str:
    """今天的完整快照：步数/距离、活动与静息卡路里、今日摄入与能量缺口、睡眠、心率血氧压力、体重、今日运动。

    注意：如果 intake.kcal 为 0，表示今天还没记食物——缺口算不出来，不要编造缺口数字。
    """
    d = _req("/api/today")
    c = d.get("consumption") or {}
    intake = (d.get("intake") or {}).get("kcal") or 0
    tdee = (c.get("resting_kcal") or 0) + (c.get("active_kcal") or 0)
    d["derived"] = {
        "tdee_kcal": round(tdee) if tdee else None,
        "deficit_kcal": round(tdee - intake) if tdee and intake else None,
        "goal_deficit_kcal": 500,
        "safe_max_deficit_kcal": round(tdee * 0.25) if tdee else None,
    }
    return _j(d)


@mcp.tool()
def health_days(days: int = 7) -> str:
    """最近 N 天的逐日汇总：步数、活动卡路里、摄入、缺口、睡眠分钟、体重。

    适合回答"这周怎么样""最近趋势"。days 取 7/14/30。
    """
    days = max(1, min(days, 90))
    out: dict[str, dict] = {}

    def put(day, k: str, v):
        if not day or v is None:
            return          # date 可能为 None（部分记录只有 epoch_s）→ 跳过，别让排序炸
        out.setdefault(str(day)[:10], {})[k] = v

    for r in _req(f"/api/records?domain=steps&limit={days}").get("records", []):
        d = _day_of(r)
        put(d, "steps", r.get("steps"))
        put(d, "distance_km", round((r.get("distance_m") or 0) / 1000, 2))
    for r in _req(f"/api/records?domain=consumption&limit={days}").get("records", []):
        d = _day_of(r)
        put(d, "resting_kcal", round(r.get("resting_kcal") or 0))
        put(d, "active_kcal", round(r.get("active_kcal") or 0))
    for r in _req(f"/api/records?domain=sleep&limit={days}").get("records", []):
        d = _day_of(r)
        put(d, "sleep_min", r.get("asleep_min"))
        put(d, "deep_min", r.get("deep_min"))
    for r in _req(f"/api/records?domain=heart_rate_daily&limit={days}").get("records", []):
        d = _day_of(r)
        put(d, "hr_avg", r.get("avg_bpm"))
        put(d, "hr_resting", r.get("resting_bpm"))
    for r in _req(f"/api/records?domain=stress_daily&limit={days}").get("records", []):
        put(_day_of(r), "stress_avg", r.get("avg_stress_level"))
    for r in _req(f"/api/records?domain=weight&limit=30").get("records", []):
        put(_day_of(r), "weight_kg", r.get("weight_kg"))
    # 摄入（含 Chopstats 导入 + App 记录 + 拍照）
    try:
        today = date.today()
        for i in range(days):
            day = (today - timedelta(days=i)).isoformat()
            k = _req(f"/api/intake?date={day}").get("kcal") or 0
            if k:
                put(day, "intake_kcal", k)
    except Exception:
        pass

    rows = [{"date": d, **v} for d, v in sorted(out.items(), key=lambda kv: kv[0])]
    return _j({"days": days, "rows": rows})


@mcp.tool()
def health_weights(days: int = 90) -> str:
    """体重历史（日期 + kg），按时间升序。用于趋势/平台期判断。单日波动是水分，别对单日大惊小怪。"""
    recs = _req(f"/api/records?domain=weight&limit={max(days, 30)}").get("records", [])
    pts = sorted(
        [{"date": _day_of(r), "epoch": r.get("epoch_s"), "kg": r.get("weight_kg"), "bmi": r.get("bmi")}
         for r in recs if r.get("weight_kg")],
        key=lambda x: x.get("epoch") or 0,
    )
    return _j({"count": len(pts), "points": pts[-max(days, 1):]})


@mcp.tool()
def health_workouts(days: int = 0, limit: int = 100) -> str:
    """运动记录：类型（中文映射）、时长、距离、平均/最大心率、消耗。

    days: 只看最近多少天（默认 0 = 全部历史）；limit: 最多返回多少条（默认 100，最大 500）。
    想一次看全，传 days=0, limit=500。
    """
    limit = max(1, min(int(limit), 500))
    recs = _req(f"/api/records?domain=workouts&limit={limit}").get("records", [])
    cutoff = (time.time() - days * 86400) if days and days > 0 else None
    out = []
    for r in recs:
        ep = r.get("start_epoch_s")
        if cutoff is not None and isinstance(ep, (int, float)) and ep < cutoff:
            continue
        out.append({
            "date": _day_of(r),
            "start_epoch": ep,
            "sport": _sport_name(r),
            "minutes": round((r.get("duration_s") or 0) / 60),
            "distance_km": round((r.get("distance_m") or 0) / 1000, 2),
            "avg_hr": r.get("avg_hr_bpm"),
            "max_hr": r.get("max_hr_bpm"),
            "kcal": r.get("total_kcal") or r.get("active_kcal"),
        })
    return _j({"count": len(out), "days": days, "limit": limit, "workouts": out})


@mcp.tool()
def health_sleep(days: int = 7) -> str:
    """睡眠：每天总时长、深睡/浅睡/REM/清醒分钟。注意云端可能把"昨晚+当天小睡"合并成一条（>12h 时提醒用户）。"""
    recs = _req(f"/api/records?domain=sleep&limit={max(days, 1)}").get("records", [])
    out = []
    for r in recs:
        mins = r.get("asleep_min") or 0
        out.append({
            "date": r.get("date"),
            "asleep_min": mins,
            "asleep_h": round(mins / 60, 1),
            "deep_min": r.get("deep_min"),
            "light_min": r.get("light_min"),
            "rem_min": r.get("rem_min"),
            "awake_min": r.get("awake_min"),
            "note": "云端可能合并多段睡眠" if mins > 720 else None,
        })
    return _j({"count": len(out), "sleep": out})


@mcp.tool()
def health_insight(days: int = 7, question: str = "") -> str:
    """AI 周报 / 追问。days 是回顾天数，question 可为空（默认给周报）。

    例：health_insight(7, "为什么这周体重没降")。返回 mode（llm/rule）和一段结论。
    """
    qs = f"?days={max(days, 1)}"
    if question:
        qs += "&q=" + urllib.parse.quote(question)
    return _j(_req("/api/insight" + qs))


@mcp.tool()
def health_sync() -> str:
    """触发一次增量同步（从小米云拉最新数据，约 3-5 秒）。用户问"现在最新数据"时可以先调它。"""
    return _j(_req("/api/sync?hot=1", timeout=180))


@mcp.tool()
def food_estimate(text: str) -> str:
    """按文字估算一餐热量，返回 items 与 total_kcal。例："鸡胸肉150g、米饭一碗、一杯牛奶"。"""
    return _j(_req("/api/food/estimate", {"text": text}, timeout=180))


# ───────────────────────── 写入 ─────────────────────────

@mcp.tool()
def log_meal(text: str, kcal: int | None = None) -> str:
    """记一餐并写入今日摄入。不给 kcal 时自动估算（服务端模型/本地食物表）。"""
    if kcal is None or kcal <= 0:
        est = _req("/api/food/estimate", {"text": text}, timeout=180)
        kcal = int(est.get("total_kcal") or 0)
        if kcal <= 0:
            return _j({"ok": False, "error": "没估出热量，请让用户给出 kcal 或更具体的食物描述", "estimate": est})
        name = text[:60]
    else:
        name = text[:60]
    res = _req("/api/intake", {"kcal": int(kcal), "name": name})
    return _j({"ok": True, "logged": {"name": name, "kcal": int(kcal)}, "today": res})


@mcp.tool()
def log_weight(kg: float, date: str = "") -> str:
    """记一次体重（kg）。date 可选，格式 YYYY-MM-DD，默认今天。"""
    payload = {"kg": float(kg)}
    if date:
        payload["date"] = date
    return _j(_req("/api/weight", payload))


@mcp.tool()
def intake_list(date: str = "") -> str:
    """某天的摄入明细（默认今天）：每条 kcal + 名称 + 来源。"""
    qs = f"?date={date}" if date else ""
    return _j(_req("/api/intake" + qs))


if __name__ == "__main__":
    mcp.run()
