#!/usr/bin/env python3
"""mi-sync —— 「打开即最新」的小米运动健康本地同步引擎（个人自用）

数据来源：小米运动健康 App 已经同步到小米云的数据（直连云端私有接口，
不走 Health Connect，国内 Android 也能用）。

用法（解释器用工作区里已装好 mifit 的 venv）：

    cd ~/xmtest
    ./.venv-mifit/bin/python mi-sync/sync.py login
    ./.venv-mifit/bin/python mi-sync/sync.py sync
    ./.venv-mifit/bin/python mi-sync/sync.py status
    ./.venv-mifit/bin/python mi-sync/sync.py serve --port 8787

设计要点：
  * 每次 sync 只拉「上次同步之后」+1 天回看的窗口，增量写 SQLite，重复拉不重复计。
  * serve 起一个本地 HTTP 服务，你的 App 打开时打一个 /api/sync?days=1 再取 /api/today，
    就是「打开即最新」。
  * 全部在本机：session 存在 ~/.mifit/session.json（含 passToken，当密码对待），
    本脚本不碰任何第三方服务器。
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn, UnixStreamServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def _load_dotenv() -> None:
    """按顺序读 .env（不覆盖已有环境变量）：MI_SYNC_DB 同级 → 脚本目录 → HOME。

    fnOS 应用把 HOME/MI_SYNC_DB 指向 ${TRIM_PKGVAR}，所以数据目录下的 .env 会被自动加载。
    """
    candidates: list[Path] = []
    db = os.environ.get("MI_SYNC_DB")
    if db:
        candidates.append(Path(db).expanduser().resolve().parent / ".env")
    candidates.append(Path(__file__).resolve().parent / ".env")
    candidates.append(Path.home() / ".env")
    for f in candidates:
        try:
            if not f.is_file():
                continue
            for line in f.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
        except Exception:
            continue


_load_dotenv()

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("MI_SYNC_DB", ROOT / "data" / "mi.db"))
"""/ **容器化部署**：用 ``MI_SYNC_DB=/data/mi.db`` 指到挂载卷。"""

TOKEN = os.environ.get("MI_SYNC_TOKEN", "")
AI_BASE = os.environ.get("MI_AI_BASE", "")          # 任何 OpenAI 兼容端点（DeepSeek / 本地 Ollama…）
AI_KEY = os.environ.get("MI_AI_KEY", "")
AI_MODEL = os.environ.get("MI_AI_MODEL", "deepseek-chat")
AI_TIMEOUT = float(os.environ.get("MI_AI_TIMEOUT", "60"))
"""接口令牌。**公网暴露时必须设置**；空 = 不校验（仅限本机/内网）。"""
FIRST_RUN_DAYS = 7          # 首次同步回溯天数
LOOKBACK_DAYS = 1           # 增量同步回看天数（防止跨零点/延迟写入漏数据）

# name, kind, client method, 主键字段（用于去重）, 单请求最大跨度(天), 中文名
DOMAINS = [
    ("steps",            "day",   "steps",            ("date",),           31, "步数/距离"),
    ("consumption",      "day",   "consumption",      ("date",),           31, "卡路里"),
    ("activity_daily",   "day",   "activity_daily",   ("date",),           31, "活力指标"),
    ("heart_rate_daily", "day",   "heart_rate_daily", ("date",),           31, "心率日汇总"),
    ("stress_daily",     "day",   "stress_daily",     ("date",),           31, "压力"),
    ("spo2_daily",       "day",   "spo2_daily",       ("date",),           31, "血氧日汇总"),
    ("sleep",            "day",   "sleep",            ("date",),           31, "睡眠"),
    ("weight",           "day",   "weight",           ("epoch_s",),        31, "体重"),
    ("workouts",         "day",   "workouts",         ("start_epoch_s",),  31, "运动记录"),
    ("heart_rate",       "dense", "heart_rate",       ("epoch_s",),         7, "心率逐点"),
    ("spo2",             "dense", "spo2",             ("epoch_s",),         7, "血氧逐点"),
]
DOMAIN_NAMES = [d[0] for d in DOMAINS]
# 「打开即最新」只拉这几个域，把等待从 ~12s 压到 ~5s
HOT_DOMAINS = ("steps", "heart_rate", "spo2", "sleep", "activity_daily")

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS rec (
    domain TEXT NOT NULL,
    rkey   TEXT NOT NULL,
    ts     INTEGER,
    data   TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (domain, rkey)
);
CREATE INDEX IF NOT EXISTS rec_domain_ts ON rec(domain, ts);
CREATE TABLE IF NOT EXISTS intake (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    ts INTEGER,
    kcal INTEGER NOT NULL,
    name TEXT,
    source TEXT,
    UNIQUE(date, ts, kcal)
);
CREATE INDEX IF NOT EXISTS intake_date ON intake(date);
CREATE TABLE IF NOT EXISTS insight_cache (
    k TEXT PRIMARY KEY, text TEXT NOT NULL, mode TEXT, at INTEGER
);
CREATE TABLE IF NOT EXISTS sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at INTEGER, domain TEXT, fetched INTEGER, upserted INTEGER, note TEXT
);
"""

_sync_lock = threading.Lock()


# ---------------------------------------------------------------- 基础工具

def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def kv_get(key: str):
    with db() as conn:
        row = conn.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
        return json.loads(row["v"]) if row else None


def kv_set(key: str, value) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
            (key, json.dumps(value, ensure_ascii=False)),
        )


def to_dict(record):
    """mifit 的记录是 dataclass；兜底处理 dict/其他。"""
    if dataclasses.is_dataclass(record):
        return dataclasses.asdict(record)
    if isinstance(record, dict):
        return record
    return {"value": repr(record)}


def record_key(data: dict, key_fields: tuple[str, ...]) -> str:
    for f in key_fields:
        if f in data and data[f] is not None:
            return str(data[f])
    blob = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return "h:" + hashlib.sha1(blob.encode()).hexdigest()[:20]


def record_ts(data: dict) -> int | None:
    for f in ("epoch_s", "start_epoch_s"):
        if isinstance(data.get(f), (int, float)):
            return int(data[f])
    if isinstance(data.get("date"), str):
        try:
            return int(datetime.strptime(data["date"], "%Y-%m-%d").timestamp())
        except ValueError:
            return None
    return None


def upsert(domain: str, rows: list[dict], key_fields: tuple[str, ...]) -> int:
    if not rows:
        return 0
    now = int(time.time())
    with db() as conn:
        for data in rows:
            conn.execute(
                "INSERT INTO rec(domain, rkey, ts, data, updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(domain, rkey) DO UPDATE SET "
                "data=excluded.data, ts=excluded.ts, updated_at=excluded.updated_at",
                (
                    domain,
                    record_key(data, key_fields),
                    record_ts(data),
                    json.dumps(data, ensure_ascii=False, default=str),
                    now,
                ),
            )
    return len(rows)


def log_sync(domain: str, fetched: int, upserted: int, note: str = "") -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO sync_log(at, domain, fetched, upserted, note) VALUES(?,?,?,?,?)",
            (int(time.time()), domain, fetched, upserted, note[:500]),
        )


# ---------------------------------------------------------------- 同步

def make_client():
    from mifit import MiFit  # noqa: WPS433  (延迟导入，login/status 无会话时可读)

    return MiFit()


def _domain_start_day(name: str, days: int | None, today: date) -> date:
    last = kv_get("last:" + name)
    if days is not None:
        return today - timedelta(days=max(0, days - 1))
    if last:
        return datetime.fromtimestamp(last).date() - timedelta(days=LOOKBACK_DAYS)
    return today - timedelta(days=FIRST_RUN_DAYS - 1)


def _fetch_one(client, spec, start_day: date, today: date, now: int) -> tuple[str, list, list, str | None]:
    """拉一个域（不写库），返回 (name, rows, notes, error)。"""
    name, kind, method, _key_fields, chunk, _label = spec
    fn = getattr(client, method)
    rows: list[dict] = []
    notes: list[str] = []
    try:
        if kind == "day":
            cursor = start_day
            while cursor <= today:
                chunk_end = min(cursor + timedelta(days=chunk - 1), today)
                res = fn(cursor.isoformat(), chunk_end.isoformat())
                rows += [to_dict(r) for r in res.records]
                notes += res.notes
                cursor = chunk_end + timedelta(days=1)
        else:
            cursor = int(datetime.combine(start_day, datetime.min.time()).timestamp())
            while cursor < now:
                chunk_end = min(cursor + chunk * 86400, now)
                res = fn(int(cursor), int(chunk_end))
                rows += [to_dict(r) for r in res.records]
                notes += res.notes
                cursor = chunk_end
    except Exception as exc:  # 单个域失败不影响其他域
        return name, rows, notes, f"{type(exc).__name__}: {exc}"
    return name, rows, notes, None


def sync(
    days: int | None = None,
    with_detail: bool = False,
    quiet: bool = False,
    only: tuple[str, ...] | None = None,
    parallel: bool = False,
) -> dict:
    """增量同步。days=None 表示按上次同步时间自动增量；给了 days 就强制回溯。

    ``parallel=True`` 时并发拉取各域（每个域之间互不依赖），写库仍串行，
    可把「打开 App 就同步」的等待从十几秒压到几秒。
    """
    with _sync_lock:
        client = make_client()
        today = date.today()
        now = int(time.time())
        summary = {"started_at": now, "days": days, "domains": {}, "notes": []}

        specs = [d for d in DOMAINS if only is None or d[0] in only]
        starts = {spec[0]: _domain_start_day(spec[0], days, today) for spec in specs}

        if parallel and len(specs) > 1:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=min(4, len(specs))) as pool:
                fetched = list(pool.map(
                    lambda spec: _fetch_one(client, spec, starts[spec[0]], today, now), specs
                ))
        else:
            fetched = [_fetch_one(client, spec, starts[spec[0]], today, now) for spec in specs]

        by_name = {row[0]: row for row in fetched}
        for spec in specs:
            name, kind, method, key_fields, chunk, label = spec
            _n, rows, notes, err = by_name[name]
            if err:
                summary["domains"][name] = {"label": label, "error": err}
                log_sync(name, 0, 0, f"error {err.split(':')[0]}")
                if not quiet:
                    print(f"  ! {label:<12} 失败：{err}", file=sys.stderr)
                continue
            upserted = upsert(name, rows, key_fields)
            kv_set("last:" + name, now)
            log_sync(name, len(rows), upserted, "; ".join(notes))
            summary["domains"][name] = {
                "label": label,
                "window_from": starts[name].isoformat(),
                "fetched": len(rows),
                "notes": notes,
            }
            if not quiet:
                extra = f"  ({len(notes)} 条提示)" if notes else ""
                print(f"  · {label:<12} {len(rows):>4} 条{extra}")

        if with_detail:
            summary["detail"] = _sync_details(client, days)
        kv_set("last_sync_at", now)
        summary["finished_at"] = int(time.time())
        return summary


def _sync_details(client, days: int | None) -> dict:
    """运动逐秒样本 + GPS（每个运动最多 3 个请求，默认不跑）。"""
    today = date.today()
    span = days or LOOKBACK_DAYS
    start = today - timedelta(days=max(0, span - 1))
    out = {}
    try:
        res = client.workout_detail(start.isoformat(), today.isoformat())
        for d in res.records:
            data = to_dict(d)
            key = str(data.get("workout", {}).get("start_epoch_s", ""))
            upsert("workout_detail", [data], ("workout",))
            out[key] = len(data.get("samples") or [])
        return {"workouts": out, "notes": res.notes}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------- 当日视图

def today_view() -> dict:
    d = date.today().isoformat()
    with db() as conn:
        def rows(domain: str) -> list[dict]:
            return [
                json.loads(r["data"])
                for r in conn.execute(
                    "SELECT data FROM rec WHERE domain=? ORDER BY ts", (domain,)
                )
            ]

        steps_today = next((r for r in rows("steps") if r.get("date") == d), None)
        sleep_today = [r for r in rows("sleep") if r.get("date") in (d, _yesterday())]
        hr_points = [r for r in rows("heart_rate") if (r.get("epoch_s") or 0) >= _day_start(d)]
        hr_daily = next((r for r in rows("heart_rate_daily") if r.get("date") == d), None)
        spo2_points = [r for r in rows("spo2") if (r.get("epoch_s") or 0) >= _day_start(d)]
        spo2_daily = next((r for r in rows("spo2_daily") if r.get("date") == d), None)
        stress = next((r for r in rows("stress_daily") if r.get("date") == d), None)
        activity = next((r for r in rows("activity_daily") if r.get("date") == d), None)
        consumption = next((r for r in rows("consumption") if r.get("date") == d), None)
        workouts = [r for r in rows("workouts") if (r.get("start_epoch_s") or 0) >= _day_start(d)]
        weight_rows = rows("weight")
        profile = rows("profile")

    return {
        "date": d,
        "last_sync_at": kv_get("last_sync_at"),
        "intake": intake_for(d),
        "steps": steps_today,
        "activity": activity,
        "consumption": consumption,
        "heart_rate": {
            "daily": hr_daily,
            "latest": hr_points[-1] if hr_points else None,
            "today_points": len(hr_points),
            "today_min": min((p["bpm"] for p in hr_points if p.get("bpm")), default=None),
            "today_max": max((p["bpm"] for p in hr_points if p.get("bpm")), default=None),
        },
        "spo2": {
            "daily": spo2_daily,
            "latest": spo2_points[-1] if spo2_points else None,
            "today_points": len(spo2_points),
        },
        "stress": stress,
        "sleep": sleep_today,
        "workouts_today": workouts,
        "weight": weight_rows[-1] if weight_rows else None,
        "profile": profile[0] if profile else None,
        "data_freshness_hint": (
            "以上数据来自小米云。若刚戴过手环却没看到最新数值，"
            "说明小米运动健康还没把手环数据同步上云：先打开一次小米运动健康（停在首页几秒）再刷新。"
        ),
    }


def _yesterday() -> str:
    return (date.today() - timedelta(days=1)).isoformat()


def _day_start(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").timestamp())





# ---------------------------------------------------------------- 导入 Chopstats 导出

def _analysis_kcal(analysis) -> int | None:
    """从 meals.analysis 里取热量：优先 total_calories，其次累加 items。"""
    obj = analysis
    if isinstance(analysis, str):
        try:
            obj = json.loads(analysis)
        except Exception:
            m = re.search(r"total[ _]?calories?[^0-9]{0,8}(\d{2,5})", analysis, re.I)
            return int(m.group(1)) if m else None
    if not isinstance(obj, dict):
        return None
    for key in ("total_calories", "calories", "total_kcal", "kcal"):
        v = obj.get(key)
        if isinstance(v, (int, float)):
            return int(v)
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
    items = obj.get("items") or obj.get("foods") or []
    if isinstance(items, list):
        total = 0
        found = False
        for it in items:
            if not isinstance(it, dict):
                continue
            for k in ("estimated_calories", "calories", "kcal"):
                v = it.get(k)
                if isinstance(v, (int, float)):
                    total += int(v); found = True; break
                if isinstance(v, str) and v.strip().isdigit():
                    total += int(v.strip()); found = True; break
        if found:
            return total
    return None


def _analysis_name(analysis) -> str:
    if isinstance(analysis, str):
        try:
            analysis = json.loads(analysis)
        except Exception:
            return "餐食"
    if isinstance(analysis, dict):
        for k in ("meal_name", "title", "summary", "description"):
            v = analysis.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()[:60]
        items = analysis.get("items")
        if isinstance(items, list) and items:
            names = [str(i.get("name") or i.get("food") or "").strip()
                     for i in items if isinstance(i, dict)]
            names = [n for n in names if n]
            if names:
                return ("、".join(names))[:60]
    return "餐食"


def import_chopstats(envelope: dict) -> dict:
    """把 Chopstats 的导出信封（format=calorie_tracker_export）灌进来。

    读 tables.meals（日期/时间/analysis）与 tables.body_weight（日期/体重）。
    重复导入不会重复计数（intake 有 (date,kcal,name) 唯一键；体重按天 upsert）。
    """
    tables = envelope.get("tables") if isinstance(envelope, dict) else None
    if not isinstance(tables, dict):
        raise ValueError("不是 Chopstats 导出文件（缺少 tables）")
    meals = tables.get("meals") or []
    weights = tables.get("body_weight") or []
    meals_added = kcal_added = weights_added = 0
    with db() as conn:
        for row in meals:
            if not isinstance(row, dict):
                continue
            date = (row.get("date") or "")[:10]
            if len(date) != 10:
                continue
            kcal = _analysis_kcal(row.get("analysis"))
            if not kcal or kcal <= 0:
                continue
            name = _analysis_name(row.get("analysis"))
            ts = _day_start(date)
            hh = (row.get("time") or "12:00")[:5]
            try:
                ts += int(hh[:2]) * 3600 + int(hh[3:5]) * 60
            except Exception:
                ts += 12 * 3600
            cur = conn.execute(
                "INSERT OR IGNORE INTO intake(date, ts, kcal, name, source) VALUES(?,?,?,?,?)",
                (date, ts, kcal, name, "chopstats"),
            )
            if cur.rowcount:
                meals_added += 1
                kcal_added += kcal
        for row in weights:
            if not isinstance(row, dict):
                continue
            date = (row.get("date") or "")[:10]
            kg = row.get("weight_kg")
            if len(date) != 10 or not isinstance(kg, (int, float)) or kg <= 0:
                continue
            data = {"epoch_s": _day_start(date) + 8 * 3600, "weight_kg": float(kg), "bmi": None}
            existed = conn.execute(
                "SELECT 1 FROM rec WHERE domain='weight' AND rkey=?", (f"import:{date}",)
            ).fetchone()
            cur = conn.execute(
                "INSERT INTO rec(domain, rkey, ts, data, updated_at) VALUES('weight',?,?,?,?) "
                "ON CONFLICT(domain, rkey) DO UPDATE SET data=excluded.data, ts=excluded.ts, "
                "updated_at=excluded.updated_at",
                (f"import:{date}", data["epoch_s"], json.dumps(data, ensure_ascii=False), int(time.time())),
            )
            weights_added += 0 if existed else 1
    log_sync("intake_import", len(meals), meals_added, f"weights={weights_added}")
    return {"ok": True, "meals_in_file": len(meals), "meals_imported": meals_added,
            "kcal_imported": kcal_added, "weights_imported": weights_added}


def intake_for(date_str: str) -> dict:
    with db() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT ts, kcal, name FROM intake WHERE date=? ORDER BY ts", (date_str,))]
    return {"date": date_str, "kcal": sum(r["kcal"] for r in rows), "count": len(rows), "items": rows}


# ---------------------------------------------------------------- AI 分析

def build_context(days: int = 7) -> dict:
    """把数据库聚合成"给模型看的一小段上下文"——绝不把 775 个心率点塞进 prompt。"""
    today = date.today()
    since = today - timedelta(days=days - 1)
    day0 = _day_start(since.isoformat())
    with db() as conn:
        def rows(domain: str):
            return [json.loads(r["data"]) for r in conn.execute(
                "SELECT data FROM rec WHERE domain=? AND ts>=? ORDER BY ts", (domain, day0)
            )]
        steps = {r["date"]: r.get("steps") for r in rows("steps") if r.get("date")}
        act = {r["date"]: r.get("active_kcal") for r in rows("activity_daily") if r.get("date")}
        cons = {r["date"]: r for r in rows("consumption") if r.get("date")}
        sleeps = {r["date"]: r.get("asleep_min") for r in rows("sleep") if r.get("date")}
        hrd = {r["date"]: r for r in rows("heart_rate_daily") if r.get("date")}
        stress = {r["date"]: r.get("avg_stress_level") for r in rows("stress_daily") if r.get("date")}
        weights = sorted(
            [(r["epoch_s"], r.get("weight_kg")) for r in rows("weight") if r.get("epoch_s")],
        )
        workouts = rows("workouts")

    per_day = []
    d = since
    while d <= today:
        k = d.isoformat()
        c = cons.get(k) or {}
        per_day.append({
            "date": k,
            "steps": steps.get(k),
            "active_kcal": act.get(k) if act.get(k) is not None else c.get("active_kcal"),
            "resting_kcal": c.get("resting_kcal"),
            "sleep_min": sleeps.get(k),
            "hr_avg": (hrd.get(k) or {}).get("avg_bpm"),
            "hr_resting": (hrd.get(k) or {}).get("resting_bpm"),
            "stress_avg": stress.get(k),
        })
        d += timedelta(days=1)

    def avg(key):
        vals = [x[key] for x in per_day if isinstance(x.get(key), (int, float))]
        return round(sum(vals) / len(vals)) if vals else None

    w_pts = [(t, w) for t, w in weights if w]
    return {
        "window_days": days,
        "today": today.isoformat(),
        "daily": per_day,
        "avg_steps": avg("steps"),
        "avg_active_kcal": avg("active_kcal"),
        "avg_sleep_min": avg("sleep_min"),
        "avg_resting_kcal": avg("resting_kcal"),
        "weight": {
            "latest_kg": w_pts[-1][1] if w_pts else None,
            "first_kg": w_pts[0][1] if w_pts else None,
            "points": len(w_pts),
            "change_kg": round(w_pts[-1][1] - w_pts[0][1], 2) if len(w_pts) >= 2 else None,
        },
        "workouts": len(workouts),
        "goal_kg": kv_get("goal_kg"),
        "target_deficit": kv_get("target_deficit") or 500,
        "intake_logged": _intake_logged_within(since.isoformat(), today.isoformat()),
        "avg_intake_kcal": _avg_intake(since.isoformat(), today.isoformat()),
    }


def _intake_logged_within(start: str, end: str) -> bool:
    with db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM intake WHERE date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    return n > 0


def _avg_intake(start: str, end: str) -> int | None:
    with db() as conn:
        row = conn.execute(
            "SELECT AVG(s) FROM (SELECT SUM(kcal) AS s FROM intake WHERE date BETWEEN ? AND ? GROUP BY date)",
            (start, end),
        ).fetchone()
    return round(row[0]) if row and row[0] else None


def rule_insight(ctx: dict) -> str:
    """没有 AI key 时的确定性兜底：结论 + 三条建议，同样遵守护栏。"""
    w = ctx["weight"]
    days = ctx["window_days"]
    lines = []
    if w.get("change_kg") is None:
        lines.append("体重只有 %d 次记录（至少 2 次、间隔 5 天以上才谈得上趋势）。" % w.get("points", 0))
    elif w["change_kg"] < -0.2:
        lines.append("这 %d 天体重下降 %.1f kg，节奏正常，保持。" % (days, abs(w["change_kg"])))
    elif w["change_kg"] > 0.2:
        lines.append("这 %d 天体重上升 %.1f kg。先核对食物记录是否漏记，再加活动量，不要直接砍热量。"
                      % (days, w["change_kg"]))
    else:
        lines.append("这 %d 天体重基本不变——可能处于平台期，也可能食物没记全。" % days)
    if ctx["avg_steps"]:
        if ctx["avg_steps"] < 6000:
            lines.append("平均步数 %d，偏低；每天加 2000 步比再少吃 100 kcal 更容易坚持。" % ctx["avg_steps"])
        else:
            lines.append("平均步数 %d，活动量达标。" % ctx["avg_steps"])
    if ctx["avg_sleep_min"]:
        h = ctx["avg_sleep_min"] / 60
        if h < 6:
            lines.append("平均睡眠 %.1f 小时，偏少；睡眠不足会推高第二天食欲，优先补到 7 小时。" % h)
        else:
            lines.append("平均睡眠 %.1f 小时，可以。" % h)
    if not ctx.get("intake_logged"):
        lines.append("还没有食物记录，能量缺口算不出来——先记 3 天再谈分析。")
    return "\n".join(lines)


SYSTEM_PROMPT = """你是用户本人的减脂助手，只根据给定数据说话。
硬性规则：
1. 不做医疗诊断，不解读为疾病，不建议药物/代餐/断食等极端手段；异常指标只提示"建议就医确认"。
2. 数据不足就直说"数据不足"，不要编造趋势。
3. 缺口（能量）由模型自己算：静息+活动=消耗；没有摄入记录时不要假装知道缺口。
4. 输出 150 字以内，结构：一句结论 + 最多 3 条可执行建议（动词开头）+（必要时）一句风险提示。
5. 用中文，口语，不用 Markdown 标题、不用 emoji。"""


def llm_insight(ctx: dict, question: str) -> str:
    """调用 OpenAI 兼容端点。失败由上层回落到规则版。"""
    if not (AI_BASE and AI_KEY):
        raise RuntimeError("no_ai_configured")
    body = {
        "model": AI_MODEL,
        "temperature": 0.3,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content":
                "数据（JSON）：" + json.dumps(ctx, ensure_ascii=False) +
                ("\n\n我的问题：" + question if question else "\n\n请给我一份本周小结。")},
        ],
    }
    req = urllib.request.Request(
        AI_BASE.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + AI_KEY},
    )
    with urllib.request.urlopen(req, timeout=AI_TIMEOUT) as resp:
        data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"].strip()


def insight(days: int = 7, question: str = "", use_ai: bool = True) -> dict:
    ctx = build_context(days)
    key = hashlib.sha1(
        json.dumps([ctx, question, AI_MODEL if use_ai else "rule"], sort_keys=True, default=str).encode()
    ).hexdigest()
    with db() as conn:
        row = conn.execute("SELECT text, mode, at FROM insight_cache WHERE k=?", (key,)).fetchone()
    if row and int(time.time()) - row["at"] < 1800:  # 30 分钟内复用
        return {"ok": True, "cached": True, "mode": row["mode"], "text": row["text"],
                "generated_at": row["at"], "context": ctx}

    mode, text = "rule", rule_insight(ctx)
    if use_ai:
        try:
            text, mode = llm_insight(ctx, question), "llm"
        except Exception as exc:
            text = rule_insight(ctx)
            mode = "rule" if "no_ai_configured" in str(exc) else "rule(" + type(exc).__name__ + ")"
    now = int(time.time())
    with db() as conn:
        conn.execute(
            "INSERT INTO insight_cache(k,text,mode,at) VALUES(?,?,?,?) "
            "ON CONFLICT(k) DO UPDATE SET text=excluded.text, mode=excluded.mode, at=excluded.at",
            (key, text, mode, now),
        )
    return {"ok": True, "cached": False, "mode": mode, "text": text, "generated_at": now, "context": ctx}


# ---------------------------------------------------------------- 看板

def _dashboard_payload() -> dict:
    """看板需要的数据：今日视图 + 心率曲线 + 近 7 天步数 + 睡眠 + 运动。"""
    today = date.today().isoformat()
    day0 = _day_start(today)
    with db() as conn:
        def rows(sql: str, args=()):
            return [json.loads(r["data"]) for r in conn.execute(sql, args)]

        hr_points = [
            r for r in rows("SELECT data FROM rec WHERE domain='heart_rate' AND ts>=? ORDER BY ts", (day0,))
            if r.get("epoch_s")
        ]
        steps_7d = sorted(
            rows("SELECT data FROM rec WHERE domain='steps' AND ts>=? ORDER BY ts", (day0 - 6 * 86400,)),
            key=lambda r: r.get("date") or "",
        )
        sleeps = rows("SELECT data FROM rec WHERE domain='sleep' ORDER BY ts DESC LIMIT 7")
        workouts = rows("SELECT data FROM rec WHERE domain='workouts' ORDER BY ts DESC LIMIT 6")
    return {"view": today_view(), "hr_points": hr_points, "steps_7d": steps_7d,
            "sleeps": sleeps, "workouts": workouts, "today": today}


def _render_dashboard() -> bytes:
    try:
        import dashboard as dash  # 与 sync.py 同目录
    except ImportError:
        import importlib.util

        spec = importlib.util.spec_from_file_location("dashboard", ROOT / "dashboard.py")
        dash = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(dash)  # type: ignore[union-attr]
    d = _dashboard_payload()
    return dash.render(
        date=d["today"], last_sync_at=kv_get("last_sync_at"), view=d["view"],
        hr_points=d["hr_points"], steps_7d=d["steps_7d"], sleeps=d["sleeps"],
        workouts=d["workouts"], token=TOKEN, version="mi-sync · " + str(DB_PATH.name),
    ).encode()




# ---------------------------------------------------------------- 面板聚合 & 令牌管理

SPORT_ZH = {
    1: "户外跑步", 2: "健走", 3: "室内跑步", 4: "登山", 6: "户外骑行", 7: "室内单车",
    8: "自由训练", 9: "泳池游泳", 10: "开放水域游泳", 11: "椭圆机", 12: "瑜伽",
    13: "划船机", 14: "跳绳", 15: "徒步", 300: "爬楼机", 301: "爬楼梯", 302: "踏步机",
    311: "体能训练", 313: "哑铃训练", 314: "杠铃训练", 324: "动感单车",
}
SPORT_EN = {"running": "跑步", "biking": "骑行", "stair_climbing_machine": "爬楼机",
            "strength_training": "力量训练"}


def _sport_zh(r: dict) -> str:
    if r.get("sport"):
        return SPORT_EN.get(r["sport"], r["sport"])
    code = r.get("source_sport_code")
    return SPORT_ZH.get(code, f"运动#{code}" if code is not None else "运动")


def _records(domain: str, limit: int = 200) -> list[dict]:
    with db() as conn:
        return [json.loads(row["data"]) for row in conn.execute(
            "SELECT data FROM rec WHERE domain=? ORDER BY ts DESC LIMIT ?", (domain, limit))]


def _day_of(r: dict) -> str | None:
    d = r.get("date")
    if isinstance(d, str) and len(d) >= 10:
        return d[:10]
    ep = r.get("epoch_s") or r.get("start_epoch_s")
    if isinstance(ep, (int, float)):
        return datetime.fromtimestamp(ep).strftime("%Y-%m-%d")
    return None


def panel_data() -> dict:
    """给控制台的一次性聚合数据（今日 + 7 天 + 体重 + 运动 + 睡眠 + 状态）。"""
    today = today_view()
    today_d = date.today()
    start = today_d - timedelta(days=6)
    by_day: dict[str, dict] = {}

    def put(day, k, v):
        if not day or v is None:
            return
        by_day.setdefault(day, {})[k] = v

    for r in _records("steps", 60):
        put(_day_of(r), "steps", r.get("steps"))
    for r in _records("consumption", 60):
        put(_day_of(r), "resting_kcal", round(r.get("resting_kcal") or 0))
        put(_day_of(r), "active_kcal", round(r.get("active_kcal") or 0))
    for r in _records("sleep", 60):
        put(_day_of(r), "sleep_min", r.get("asleep_min"))
        put(_day_of(r), "deep_min", r.get("deep_min"))
    for r in _records("heart_rate_daily", 60):
        put(_day_of(r), "hr_avg", r.get("avg_bpm"))
        put(_day_of(r), "hr_resting", r.get("resting_bpm"))
    for r in _records("stress_daily", 60):
        put(_day_of(r), "stress_avg", r.get("avg_stress_level"))
    for r in _records("weight", 120):
        put(_day_of(r), "weight_kg", r.get("weight_kg"))

    # 7 天（含今日）每天补 intake
    days = []
    for i in range(6, -1, -1):
        d = (today_d - timedelta(days=i)).isoformat()
        row = {"date": d, **by_day.get(d, {})}
        ik = intake_for(d)["kcal"]
        if ik:
            row["intake_kcal"] = ik
        days.append(row)

    # 体重（最近 60 条，升序）
    ws = []
    for r in _records("weight", 60):
        if r.get("weight_kg"):
            ws.append({"date": _day_of(r), "epoch": r.get("epoch_s"),
                       "kg": r.get("weight_kg"), "bmi": r.get("bmi")})
    ws.sort(key=lambda x: x.get("epoch") or 0)

    # 运动（全部，最多 200）
    wks = []
    for r in _records("workouts", 200):
        ep = r.get("start_epoch_s")
        wks.append({
            "date": _day_of(r),
            "start_epoch": ep,
            "sport": _sport_zh(r),
            "minutes": round((r.get("duration_s") or 0) / 60),
            "distance_km": round((r.get("distance_m") or 0) / 1000, 2),
            "avg_hr": r.get("avg_hr_bpm"),
            "max_hr": r.get("max_hr_bpm"),
            "kcal": r.get("total_kcal") or r.get("active_kcal"),
        })

    # 睡眠（最近 14 条）
    sleeps = []
    for r in _records("sleep", 14):
        sleeps.append({
            "date": _day_of(r), "asleep_min": r.get("asleep_min"),
            "deep_min": r.get("deep_min"), "light_min": r.get("light_min"),
            "rem_min": r.get("rem_min"), "awake_min": r.get("awake_min"),
        })

    with db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM rec").fetchone()[0]

    st = status_view()
    st.pop("ok", None)
    return {
        "ok": True,
        "version": "1.2.6",
        "db_path": str(DB_PATH),
        "status": st,
        "today": today,
        "days": days,
        "weights": ws,
        "workouts": wks[:8],
        "workouts_all": wks,
        "workouts_total": len(wks),
        "sleeps": sleeps,
        "latest_weight": (ws[-1] if ws else None),
        "scheduler_min": int(os.environ.get("MI_SYNC_INTERVAL_MIN", "20") or "0"),
        "total_records": total,
    }


def _save_token(tok: str) -> None:
    """把令牌写入数据目录 .env，并热更新当前进程（无需重启）。"""
    global TOKEN
    TOKEN = (tok or "").strip()
    os.environ["MI_SYNC_TOKEN"] = TOKEN
    env = DB_PATH.parent / ".env"
    lines = env.read_text().splitlines() if env.exists() else []
    lines = [l for l in lines if not l.strip().startswith("MI_SYNC_TOKEN=")]
    if TOKEN:
        lines.append(f"MI_SYNC_TOKEN={TOKEN}")
    try:
        env.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")
        os.chmod(env, 0o600)
    except Exception:
        pass


def _gen_token() -> str:
    import secrets
    return secrets.token_hex(32)


# ---------------------------------------------------------------- 扫码登录管理

_login_lock = threading.Lock()
_login_state: dict = {"state": "idle", "login_url": None, "qr_image": None,
                      "message": "", "proc": None, "started_at": None,
                      "qr_at": None, "confirm_url": None, "attempts": 0,
                      "cancelled": False, "auto": False}
_LOGIN_MAX_RETRIES = 10


def _session_file() -> Path:
    return Path.home() / ".mifit" / "session.json"


def login_status() -> dict:
    st = _login_state
    return {
        "state": st["state"],
        "login_url": st["login_url"],
        "qr_image": st["qr_image"],
        "message": st["message"],
        "logged_in": _session_file().exists(),
        "started_at": st["started_at"],
        "qr_at": st.get("qr_at"),
        "confirm_url": st.get("confirm_url"),
        "attempts": st.get("attempts", 0),
    }


def _login_pump(proc) -> None:
    """读取 `sync.py login` 子进程输出，维护可轮询的登录状态。

    - 解析 Login URL / QR image（mifit 登录二维码）
    - 小米要求安全验证（NotificationRequiredError）→ 暴露确认链接，不再自动换码
    - 二维码过期（子进程退出且无会话）→ 自动换新码，最多 _LOGIN_MAX_RETRIES 次
    """
    import re as _re
    last_lines: list[str] = []
    pending_confirm = False
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.strip():
                last_lines.append(line.strip())
                last_lines = last_lines[-6:]
            if "security confirmation" in line or "Open this URL" in line:
                pending_confirm = True
                print(f"[login] {line.strip()}", flush=True)
            elif line.strip().lower().startswith("error") or "失败" in line:
                print(f"[login] {line.strip()}", flush=True)
            if pending_confirm:
                m3 = _re.search(r"(https?://\S+)", line)
                if m3:
                    _login_state["confirm_url"] = m3.group(1)
                    _login_state["state"] = "confirm"
            m = _re.search(r"Login URL:\s*(https?://\S+)", line)
            if m:
                _login_state["login_url"] = m.group(1)
                _login_state["state"] = "waiting"
                print(f"[login] QR ticket: {m.group(1)[:70]}…", flush=True)
            m2 = _re.search(r"QR image:\s*(https?://\S+)", line)
            if m2:
                _login_state["qr_image"] = m2.group(1)
                _login_state["state"] = "waiting"
                _login_state["qr_at"] = int(time.time())
    finally:
        rc = proc.wait()
        print(f"[login] subprocess exited rc={rc}", flush=True)
        if _session_file().exists():
            _login_state.update({"state": "ok", "message": "登录成功", "proc": None,
                                 "login_url": None, "qr_image": None, "confirm_url": None})
        elif _login_state.get("cancelled"):
            _login_state.update({"state": "idle", "proc": None, "login_url": None,
                                 "qr_image": None, "confirm_url": None})
        elif _login_state["state"] == "confirm" or pending_confirm:
            _login_state["state"] = "confirm"
            _login_state["proc"] = None
            _login_state["message"] = "小米要求安全验证：打开确认链接完成后再重新生成二维码"
            _login_state["login_url"] = None
            _login_state["qr_image"] = None
        else:
            _login_state["message"] = last_lines[-1] if last_lines else f"退出码 {rc}"
            print(f"[login] result: {_login_state['message'][:180]}", flush=True)
            _login_state["proc"] = None
            _login_state["login_url"] = None
            _login_state["qr_image"] = None
            if _login_state.get("auto"):
                attempts = int(_login_state.get("attempts") or 0) + 1
                _login_state["attempts"] = attempts
                if attempts >= _LOGIN_MAX_RETRIES:
                    _login_state.update({"state": "failed",
                                         "message": "二维码多次过期，请重新生成"})
                else:
                    # 二维码过期（约 2 分钟）→ 自动换一张新码
                    time.sleep(1)
                    try:
                        _spawn_login_locked()
                    except Exception:
                        _login_state["state"] = "failed"
            else:
                _login_state.update({"state": "failed", "login_url": None, "qr_image": None})


def _spawn_login_locked() -> None:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "sync.py"), "login"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
    )
    _login_state.update({"state": "starting", "login_url": None, "qr_image": None,
                         "message": "", "proc": proc, "started_at": int(time.time()),
                         "qr_at": None, "confirm_url": None,
                         "cancelled": False, "auto": True})
    threading.Thread(target=_login_pump, args=(proc,), daemon=True).start()


def start_login() -> dict:
    with _login_lock:
        proc = _login_state.get("proc")
        if proc and proc.poll() is None and _login_state.get("state") in ("starting", "waiting"):
            return login_status()
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        _login_state["attempts"] = 0
        _spawn_login_locked()
    return login_status()


def cancel_login() -> dict:
    with _login_lock:
        _login_state["cancelled"] = True
        proc = _login_state.get("proc")
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        _login_state.update({"state": "idle", "login_url": None, "qr_image": None,
                             "message": "", "proc": None, "confirm_url": None})
    return login_status()


def status_view() -> dict:
    last_sync = kv_get("last_sync_at")
    domains = {}
    with db() as conn:
        for name, _kind, _m, _k, _c, label in DOMAINS:
            n, mx = conn.execute(
                "SELECT COUNT(*), MAX(ts) FROM rec WHERE domain=?", (name,)).fetchone()
            domains[name] = {"label": label, "count": n, "last": mx or kv_get("last:" + name)}
    return {
        "ok": True,
        "logged_in": _session_file().exists(),
        "last_sync_at": last_sync,
        "domains": domains,
        "requires_token": bool(TOKEN),
        "ai": {"configured": bool(AI_BASE and AI_KEY), "model": AI_MODEL if AI_BASE else None},
    }


def _panel_html(base: str = "") -> str:
    """渲染控制台；base 为统一网关前缀（如 /app/mihealthmcp），直连端口时为空。"""
    try:
        import panel as _panel
    except ImportError:
        import importlib.util as _ilu
        spec = _ilu.spec_from_file_location("panel", ROOT / "panel.py")
        _panel = _ilu.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(_panel)  # type: ignore[union-attr]
    return _panel.render(base)


# ---------------------------------------------------------------- HTTP 服务

class ThreadingUnixHTTPServer(ThreadingMixIn, UnixStreamServer):
    """给 fnOS 统一网关用的 Unix Socket HTTP 服务（转发 /app/<appname>）。"""
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    server_version = "mi-sync/1.0"

    def address_string(self):  # Unix socket 没有 client_address[0]
        ca = getattr(self, "client_address", "")
        try:
            host = ca[0]
            if host:
                return host
        except Exception:
            pass
        return "gateway" if getattr(self.server, "is_gateway", False) else "-"

    def _send(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str, code: int = 200) -> None:
        data = html.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, ctype: str = "image/png") -> None:
        try:
            data = path.read_bytes()
        except Exception:
            return self._send({"ok": False, "error": "not found"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def _send_panel(self) -> None:
        base = getattr(self.server, "gateway_prefix", "") if getattr(self, "_in_gateway", False) else ""
        self._send_html(_panel_html(base))

    def _gateway_admin(self) -> bool:
        """信任 fnOS 统一网关转发的身份头（仅 Unix Socket 入口，且仅管理员）。"""
        if not getattr(self.server, "is_gateway", False):
            return False
        if not getattr(self, "_in_gateway", False):
            return False
        is_admin = (self.headers.get("X-Trim-Isadmin") or "").strip().lower() == "true"
        uid = (self.headers.get("X-Trim-Userid") or "").strip()
        return is_admin and bool(uid)

    def _public_base(self) -> str:
        env = os.environ.get("MI_PUBLIC_BASE", "").strip().rstrip("/")
        if env:
            return env
        host = (self.headers.get("Host") or "").strip()
        port = "47631"
        mb = os.environ.get("MI_SYNC_BASE", "")
        if mb.startswith("http://") and ":" in mb.split("//", 1)[1]:
            port = mb.rsplit(":", 1)[1].split("/", 1)[0]
        if host and ":" in host and not host.startswith("127.0.0.1"):
            return f"http://{host}"
        return f"http://{(host.split(':')[0] or '127.0.0.1')}:{port}"

    def _send_qr_page(self):
        """扫码页：显示当前最新登录二维码（自动刷新），供随时扫码。"""
        import re
        log = ROOT / "data" / "login_loop.log"
        url = img = None
        if log.exists():
            txt = log.read_text(errors="replace")
            urls = re.findall(r"Login URL:\s*(https://\S+)", txt)
            imgs = re.findall(r"QR image:\s*(https://\S+)", txt)
            if urls:
                url = urls[-1]
            if imgs:
                img = imgs[-1]
        logged_in = (Path.home() / ".mifit" / "session.json").exists()
        last = kv_get("last_sync_at")
        body = f"""<!doctype html><meta charset=utf-8>
<meta http-equiv=refresh content=8>
<title>mi-sync 扫码登录</title>
<style>body{{font-family:-apple-system,system-ui,sans-serif;max-width:640px;margin:24px auto;padding:0 16px;color:#222}}
code{{background:#f4f4f4;padding:2px 6px;border-radius:4px;font-size:12px;word-break:break-all}}
h1{{font-size:18px}} .ok{{color:#0a7d33}} .no{{color:#b3261e}}</style>
<h1>小米运动健康 · 扫码登录</h1>
<p>登录状态：{'<span class=ok>已登录 ✅</span>' if logged_in else '<span class=no>未登录</span>'}
{'' if not last else '| 上次同步：' + datetime.fromtimestamp(last).strftime('%m-%d %H:%M')}</p>
{'' if not img else f'<p><img src="{img}" width=300 height=300 alt=QR style="border:1px solid #ddd;border-radius:8px"></p><p>用<b>小米运动健康</b>扫一扫；页面每 8 秒换一张新码。</p>' if not logged_in else ''}
{'' if url is None else f'<details><summary>打不开二维码？点这里用链接</summary><p><code>{url}</code></p></details>'}
<hr><p style="font-size:13px;color:#666">
已登录后本页会自动变成状态页。数据接口：<code>/api/sync?hot=1</code>、<code>/api/today</code></p>"""
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):  # noqa: N802
        self.do_GET()

    def do_DELETE(self):  # noqa: N802
        self.do_GET()

    def do_OPTIONS(self):  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def _authorized(self, qs) -> bool:
        if self._gateway_admin():
            return True
        if not TOKEN:
            return True
        given = self.headers.get("X-Auth-Token") or (qs.get("token", [""])[0])
        import hmac
        return bool(given) and hmac.compare_digest(given, TOKEN)

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        prefix = getattr(self.server, "gateway_prefix", "")
        self._in_gateway = bool(prefix and (path == prefix or path.startswith(prefix + "/")))
        if self._in_gateway:
            path = path[len(prefix):] or "/"
        qs = parse_qs(parsed.query)
        route = path.rstrip("/") or "/"

        def q(name, default=None):
            return qs.get(name, [default])[0]

        try:
            if route == "/api/ping":
                return self._send({"ok": True, "service": "mi-sync", "ts": int(time.time()),
                                   "requires_token": bool(TOKEN),
                                   "gateway": self._gateway_admin()})

            if route in ("/", "/panel"):
                return self._send_panel()

            if route == "/icon.png":
                return self._send_file(ROOT / "ui" / "images" / "icon_256.png")

            if route == "/api/login/qr":
                import urllib.request as _ur
                url = q("t") or (_login_state.get("qr_image") or "")
                import urllib.parse as _up
                if not url.startswith("https://account.xiaomi.com/"):
                    return self._send({"ok": False, "error": "只代理 account.xiaomi.com 的二维码"}, 400)
                try:
                    with _ur.urlopen(url, timeout=15) as r:
                        data = r.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(data)
                    return
                except Exception as exc:
                    return self._send({"ok": False, "error": str(exc)}, 502)

            if route == "/api/token" and not TOKEN:
                if self.command == "POST":
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                        payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}") if n else {}
                        tok = (payload.get("token") or "").strip() or _gen_token()
                        _save_token(tok)
                        return self._send({"ok": True, "configured": True, "token": tok})
                    except Exception as exc:
                        return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)
                return self._send({"ok": True, "configured": False, "token": ""})

            if not self._authorized(qs):
                return self._send({"ok": False, "error": "unauthorized",
                                   "hint": "带上 X-Auth-Token 头或 ?token="}, 401)

            if route == "/dashboard":
                body = _render_dashboard()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            if route in ("/proto", "/app"):
                f = ROOT / "prototype.html"
                if not f.exists():
                    return self._send({"ok": False, "error": "prototype.html 未部署"}, 404)
                body = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            if route in ("/qr", "/api/qr"):
                return self._send_qr_page()

            if route == "/api/intake" and self.command == "POST":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
                    d = (payload.get("date") or date.today().isoformat())[:10]
                    kcal = int(payload.get("kcal") or 0)
                    name = (payload.get("name") or "餐食")[:60]
                    if kcal <= 0:
                        return self._send({"ok": False, "error": "kcal 必须 > 0"}, 400)
                    ts = _day_start(d) + 12 * 3600
                    with db() as conn:
                        conn.execute(
                            "INSERT OR IGNORE INTO intake(date, ts, kcal, name, source) VALUES(?,?,?,?,?)",
                            (d, ts, kcal, name, "app"),
                        )
                    return self._send({"ok": True, **intake_for(d)})
                except Exception as exc:
                    return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)

            if route == "/api/intake":
                day = q("date") or date.today().isoformat()
                return self._send({"ok": True, **intake_for(day)})

            if route == "/api/weight" and self.command == "POST":
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
                    kg = float(payload.get("kg") or 0)
                    d = (payload.get("date") or date.today().isoformat())[:10]
                    if not (20 <= kg <= 400):
                        return self._send({"ok": False, "error": "kg 不合理（20–400）"}, 400)
                    epoch = _day_start(d) + 8 * 3600
                    data = {"epoch_s": epoch, "weight_kg": kg, "bmi": None, "date": d}
                    with db() as conn:
                        conn.execute(
                            "INSERT INTO rec(domain, rkey, ts, data, updated_at) VALUES('weight',?,?,?,?) "
                            "ON CONFLICT(domain, rkey) DO UPDATE SET data=excluded.data, ts=excluded.ts, "
                            "updated_at=excluded.updated_at",
                            (f"manual:{d}", epoch, json.dumps(data, ensure_ascii=False), int(time.time())),
                        )
                    return self._send({"ok": True, "date": d, "kg": kg})
                except Exception as exc:
                    return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)

            if route == "/api/food/estimate":  # POST {"text": "..."}
                if self.command != "POST":
                    return self._send({"ok": False, "error": "请用 POST"}, 405)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
                    text = (payload.get("text") or "").strip()
                    if not text:
                        return self._send({"ok": False, "error": "text 不能为空"}, 400)
                    import importlib.util as _ilu
                    spec_ = _ilu.spec_from_file_location("food_ai", ROOT / "food_ai.py")
                    food_ai = _ilu.module_from_spec(spec_)  # type: ignore[arg-type]
                    spec_.loader.exec_module(food_ai)  # type: ignore[union-attr]
                    return self._send({"ok": True, **food_ai.estimate(text)})
                except Exception as exc:
                    return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)

            if route == "/api/food/photo":  # POST {image_base64, mime, apply}
                if self.command != "POST":
                    return self._send({"ok": False, "error": "请用 POST"}, 405)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > 25 * 1024 * 1024:
                        return self._send({"ok": False, "error": "图片太大（>25MB）"}, 413)
                    payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}")
                    img = payload.get("image_base64") or ""
                    mime = payload.get("mime") or "image/jpeg"
                    apply_ = bool(payload.get("apply", True))
                    import importlib.util as _ilu
                    spec_ = _ilu.spec_from_file_location("food_ai", ROOT / "food_ai.py")
                    food_ai = _ilu.module_from_spec(spec_)  # type: ignore[arg-type]
                    spec_.loader.exec_module(food_ai)  # type: ignore[union-attr]
                    day = date.today().isoformat()
                    recent = intake_for(day)["items"][-5:]
                    res = food_ai.analyze_photo(img, mime, recent)
                    applied = None
                    if apply_ and res.get("ok") and res.get("is_food"):
                        if res.get("leftover_of"):
                            name = f"剩菜扣减：{res.get('target_name') or '餐食'}"
                            ts = _day_start(day) + 21 * 3600
                            with db() as conn:
                                conn.execute(
                                    "INSERT INTO intake(date, ts, kcal, name, source) VALUES(?,?,?,?,?)",
                                    (day, ts, int(res["adjustment_kcal"]), name[:60], "leftover"),
                                )
                        else:
                            name = (res.get("description") or "拍照记录")[:60]
                            ts = int(time.time())
                            with db() as conn:
                                conn.execute(
                                    "INSERT INTO intake(date, ts, kcal, name, source) VALUES(?,?,?,?,?)",
                                    (day, ts, int(res["total_kcal"]), name, "photo"),
                                )
                        applied = intake_for(day)
                    return self._send({"ok": bool(res.get("ok", False)), "analysis": res,
                                       "intake": applied or intake_for(day)})
                except Exception as exc:
                    return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)

            if route == "/api/import/chopstats":  # POST
                if self.command != "POST":
                    return self._send({"ok": False, "error": "请用 POST"}, 405)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(n).decode("utf-8", "replace") if n else "{}"
                    envelope = json.loads(raw)
                    return self._send(import_chopstats(envelope))
                except Exception as exc:
                    return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)

            if route == "/api/insight":
                days = int(q("days") or 7)
                question = q("q") or ""
                use_ai = q("ai") != "0"
                return self._send(insight(days=max(1, min(90, days)), question=question, use_ai=use_ai))

            if route == "/api/panel/data":
                data = panel_data()
                data["mcp_base"] = self._public_base()
                data["gateway"] = self._gateway_admin()
                return self._send(data)

            if route == "/api/token":
                if self.command == "POST":
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                        payload = json.loads(self.rfile.read(n).decode("utf-8", "replace") or "{}") if n else {}
                        tok = (payload.get("token") or "").strip() or _gen_token()
                        _save_token(tok)
                        return self._send({"ok": True, "configured": True, "token": tok})
                    except Exception as exc:
                        return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 400)
                if self.command == "DELETE":
                    _save_token("")
                    return self._send({"ok": True, "configured": False, "token": ""})
                return self._send({"ok": True, "configured": bool(TOKEN), "token": TOKEN})

            if route == "/api/status":
                return self._send(status_view())

            if route == "/api/login/status":
                return self._send({"ok": True, **login_status()})

            if route == "/api/login/start":
                if self.command != "POST":
                    return self._send({"ok": False, "error": "请用 POST"}, 405)
                return self._send({"ok": True, **start_login()})

            if route == "/api/login/cancel":
                if self.command != "POST":
                    return self._send({"ok": False, "error": "请用 POST"}, 405)
                return self._send({"ok": True, **cancel_login()})

            if route == "/api/health":
                last = kv_get("last_sync_at")
                return self._send({
                    "ok": True,
                    "session": (Path.home() / ".mifit" / "session.json").exists(),
                    "last_sync_at": last,
                    "db": str(DB_PATH),
                    "db_exists": DB_PATH.exists(),
                })

            if route == "/api/sync":
                days = q("days")
                days = int(days) if days not in (None, "", "auto") else None
                hot = q("hot") == "1"
                summary = sync(
                    days=days,
                    with_detail=q("detail") == "1",
                    only=HOT_DOMAINS if hot else None,
                    parallel=hot or q("parallel") == "1",
                )
                return self._send({"ok": True, "summary": summary, "today": today_view()})

            if route == "/api/today":
                return self._send({"ok": True, **today_view()})

            if route == "/api/records":
                domain = q("domain")
                if domain not in DOMAIN_NAMES:
                    return self._send({"ok": False, "error": f"domain 必须是 {DOMAIN_NAMES}"}, 400)
                limit = int(q("limit") or 500)
                with db() as conn:
                    rows = [
                        json.loads(r["data"])
                        for r in conn.execute(
                            "SELECT data FROM rec WHERE domain=? ORDER BY ts DESC LIMIT ?",
                            (domain, limit),
                        )
                    ]
                return self._send({"ok": True, "domain": domain, "count": len(rows), "records": rows})

            if route == "/api/export":
                with db() as conn:
                    out = {}
                    for domain in DOMAIN_NAMES:
                        out[domain] = [
                            json.loads(r["data"])
                            for r in conn.execute(
                                "SELECT data FROM rec WHERE domain=? ORDER BY ts", (domain,)
                            )
                        ]
                return self._send({"ok": True, "exported_at": int(time.time()), "data": out})

            return self._send({"ok": False, "error": "not found", "routes": [
                "/api/ping", "/api/sync?days=1", "/api/today",
                "/api/records?domain=heart_rate&limit=200", "/api/export",
            ]}, 404)
        except Exception as exc:
            if type(exc).__name__ in AUTH_ERRORS:
                return self._send({"ok": False, "error": "未登录或会话已失效",
                                   "hint": "先运行 sync.py login 扫码"}, 401)
            return self._send({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)


def _scheduler_loop(interval_s: int) -> None:
    """后台定时全量增量同步（fnOS / Docker 自包含运行，不依赖外部 timer）。"""
    while True:
        time.sleep(interval_s)
        try:
            if not _session_file().exists():
                continue
            res = sync(quiet=True)
            errs = [k for k, v in (res.get("domains") or {}).items() if "error" in v]
            log_sync("scheduler", 0, 0, ("errors: " + ",".join(errs)) if errs else "ok")
        except Exception as exc:
            log_sync("scheduler", 0, 0, f"{type(exc).__name__}: {exc}")


def serve(port: int, host: str, gateway_socket: str = "", gateway_prefix: str = "") -> None:
    global TOKEN
    # 首次启动自动生成令牌（fnOS：面板走统一网关鉴权，令牌给 MCP / API 用）
    if os.environ.get("MI_AUTO_TOKEN") == "1" and not TOKEN:
        envf = DB_PATH.parent / ".env"
        env_txt = envf.read_text() if envf.exists() else ""
        if "MI_SYNC_TOKEN=" not in env_txt:
            _save_token(_gen_token())
            print("已自动生成访问令牌并写入数据目录 .env（在控制台「设置」里可查看/复制）")
    if host not in ("127.0.0.1", "localhost", "::1") and not TOKEN:
        print("⚠️  你正在把接口绑定到非本机地址，但**没有设置令牌**。\n"
              "    任何人访问到该端口都能读取你的健康数据。\n"
              "    请加 --token 或环境变量 MI_SYNC_TOKEN=<一长串随机字符>。\n", file=sys.stderr)
    srv = ThreadingHTTPServer((host, port), Handler)
    interval_min = int(os.environ.get("MI_SYNC_INTERVAL_MIN", "20") or "0")
    if interval_min > 0:
        threading.Thread(target=_scheduler_loop, args=(interval_min * 60,), daemon=True).start()
        print(f"定时同步：每 {interval_min} 分钟（MI_SYNC_INTERVAL_MIN=0 可关闭）")
    gw = None
    if gateway_socket:
        import os as _os
        try:
            if _os.path.exists(gateway_socket):
                _os.unlink(gateway_socket)
        except Exception:
            pass
        gw = ThreadingUnixHTTPServer(gateway_socket, Handler)
        gw.gateway_prefix = gateway_prefix or f"/app/{os.environ.get('TRIM_APPNAME', 'mihealthmcp')}"
        gw.is_gateway = True
        try:
            _os.chmod(gateway_socket, 0o660)
        except Exception:
            pass
        threading.Thread(target=gw.serve_forever, daemon=True).start()
        print(f"统一网关入口：{gw.gateway_prefix} → {gateway_socket}（仅管理员）")
    print(f"mi-sync API 已启动：http://{host}:{port}   （鉴权：{'开' if TOKEN else '关'}）")
    print("  首次请先跑一次 `sync.py sync`；之后 App 打开时打 /api/sync?hot=1 再取 /api/today")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        srv.server_close()
        if gw is not None:
            gw.server_close()
            try:
                os.unlink(gateway_socket)
            except Exception:
                pass


# ---------------------------------------------------------------- 命令

def cmd_login(_args) -> int:
    mifit_bin = Path(sys.executable).parent / "mifit"
    cmd = [str(mifit_bin), "login"] if mifit_bin.exists() else [sys.executable, "-m", "mifit", "login"]
    print("开始扫码登录（用手机上的小米运动健康扫终端里的二维码，或直接打开登录链接）")
    return subprocess.call(cmd)


AUTH_ERRORS = ("AuthError", "RenewalError")


def _print_auth_hint() -> None:
    print("没有可用的登录会话。先执行：\n"
          "    ./.venv-mifit/bin/python mi-sync/sync.py login\n"
          "扫码用小米运动健康 App 确认，会话会存到 ~/.mifit/session.json。", file=sys.stderr)


def cmd_sync(args) -> int:
    t0 = time.time()
    print(f"开始同步（{'强制回溯 %d 天' % args.days if args.days else '自动增量'}）…")
    try:
        only = None
        if args.only:
            only = tuple(HOT_DOMAINS) if args.only == "hot" else tuple(
                x.strip() for x in args.only.split(",") if x.strip()
            )
        summary = sync(days=args.days, with_detail=args.with_detail, only=only)
    except Exception as exc:
        if type(exc).__name__ in AUTH_ERRORS:
            _print_auth_hint()
            return 2
        raise
    errs = [n for n, v in summary["domains"].items() if "error" in v]
    print(f"完成，用时 {time.time() - t0:.1f}s" + (f"，{len(errs)} 个域失败" if errs else ""))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if errs and len(errs) == len(DOMAINS) else 0


def cmd_status(_args) -> int:
    session_file = Path.home() / ".mifit" / "session.json"
    print(f"会话文件：{session_file}  {'存在' if session_file.exists() else '不存在（先跑 login）'}")
    if not DB_PATH.exists():
        print(f"数据库：{DB_PATH} 尚未创建（先跑 sync）")
        return 0
    last = kv_get("last_sync_at")
    print(f"数据库：{DB_PATH}")
    print(f"上次同步：{datetime.fromtimestamp(last) if last else '从未'}")
    with db() as conn:
        for name, _kind, _m, _k, _c, label in DOMAINS:
            n, newest = conn.execute(
                "SELECT COUNT(*), MAX(ts) FROM rec WHERE domain=?", (name,)
            ).fetchone()
            newest_s = datetime.fromtimestamp(newest).strftime("%m-%d %H:%M") if newest else "-"
            print(f"  {label:<12} {n:>6} 条   最新 {newest_s}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="小米运动健康本地同步引擎（个人自用）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("login", help="扫码登录小米账号（写 ~/.mifit/session.json）").set_defaults(fn=cmd_login)

    p = sub.add_parser("sync", help="增量同步到本地 SQLite")
    p.add_argument("--days", type=int, default=None, help="强制回溯天数（默认按上次同步增量）")
    p.add_argument("--with-detail", action="store_true", help="同时拉运动逐秒样本+GPS（慢）")
    p.add_argument("--parallel", action="store_true", help="并发拉取各域（更快）")
    p.add_argument("--only", default=None,
                   help="只同步指定域，逗号分隔（如 steps,heart_rate）；hot = " + ",".join(HOT_DOMAINS))
    p.set_defaults(fn=cmd_sync)

    sub.add_parser("status", help="查看会话/数据库/各域条数").set_defaults(fn=cmd_status)

    p = sub.add_parser("serve", help="起本地 JSON API，供你的 App 调用")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--host", default="127.0.0.1", help="要手机访问就填 0.0.0.0")
    p.add_argument("--token", default=None,
                   help="接口令牌（也可用环境变量 MI_SYNC_TOKEN）；公网暴露必须设置")
    p.add_argument("--gateway-socket", default="", help="fnOS 统一网关 Unix Socket 路径（如 ${TRIM_APPDEST}/app.sock）")
    p.add_argument("--gateway-prefix", default="", help="统一网关前缀（如 /app/mihealthmcp）")

    def _serve_cmd(a):
        global TOKEN
        if a.token:
            TOKEN = a.token
        serve(a.port, a.host, gateway_socket=a.gateway_socket, gateway_prefix=a.gateway_prefix)
        return 0

    p.set_defaults(fn=_serve_cmd)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
