#!/usr/bin/env python3
"""mi-sync 看板渲染（纯服务端 SVG，无外部 JS/CSS 依赖，手机端优先）。

由 sync.py 的 /dashboard 路由调用：

    render(date_str, last_sync_at, view, hr_points, steps_7d, sleeps, workouts, token)
"""
from __future__ import annotations

from datetime import datetime, time as _time

STAGE_COLORS = {
    "awake": "#f2b134",
    "light": "#7aa2f7",
    "deep": "#3b5bdb",
    "rem": "#9c6bde",
    "unknown": "#adb5bd",
}
SPORT_CODE_ZH = {1: "跑步", 2: "健走", 3: "骑行", 4: "游泳", 6: "徒步", 8: "室内跑"}  # 推测，待你确认后修正
STAGE_ZH = {"awake": "清醒", "light": "浅睡", "deep": "深睡", "rem": "REM", "unknown": "未知"}

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1b1f24;--muted:#6b7280;--line:#e5e7eb;
--blue:#2563eb;--green:#0a7d33;--red:#d92d20}
*{box-sizing:border-box}
html,body{overflow-x:hidden}
body{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:880px;margin:0 auto;padding:16px 14px 60px;overflow-x:hidden}
header{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{font-size:20px;margin:6px 0 2px}
h2{font-size:14px;margin:0 0 10px;color:var(--muted);font-weight:600;letter-spacing:.02em}
.meta{font-size:12px;color:var(--muted)}
button{font:inherit;font-size:13px;padding:8px 14px;border-radius:10px;border:1px solid var(--line);
background:#fff;color:var(--ink);cursor:pointer}
button:active{transform:scale(.98)}
button[disabled]{opacity:.55;cursor:default}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:14px 0}
@media (max-width:560px){.cards{grid-template-columns:repeat(2,1fr)}.card .v{font-size:20px}}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.scroll table{min-width:420px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.card .k{font-size:12px;color:var(--muted);margin-bottom:6px}
.card .v{font-size:22px;font-weight:650;line-height:1.15}
.card .u{font-size:12px;color:var(--muted);font-weight:400;margin-left:3px}
.card .s{font-size:12px;color:var(--muted);margin-top:4px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0;
overflow-x:auto}
.panel h2,.panel .legend{position:relative}
*{min-width:0}
.legend{flex-wrap:wrap;overflow-wrap:anywhere}
.legend span{white-space:normal}
svg{display:block;width:100%;max-width:100%;height:auto}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-top:8px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 4px;border-bottom:1px solid var(--line)}
th{font-weight:600;color:var(--muted);font-size:12px}
td.num{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:99px;background:#eef2ff;color:#3730a3}
.empty{color:var(--muted);font-size:13px}
footer{margin-top:18px;font-size:12px;color:var(--muted);line-height:1.7;overflow-wrap:anywhere}
footer a{word-break:break-all}
a{color:var(--blue);text-decoration:none}
"""


def _fmt_hm(epoch: int | None) -> str:
    if not epoch:
        return "—"
    return datetime.fromtimestamp(epoch).strftime("%d日 %H:%M")


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


# ---------------------------------------------------------------- 图表

def _hr_chart(points: list[dict], day: str) -> str:
    pts = [(p["epoch_s"], p.get("bpm")) for p in points if p.get("epoch_s") and p.get("bpm")]
    if len(pts) < 2:
        return '<p class="empty">今天还没有心率采样点（云端同步后会显示）。</p>'
    day0 = int(datetime.strptime(day, "%Y-%m-%d").timestamp())
    xs = [max(0, t - day0) for t, _ in pts]
    ys = [v for _, v in pts]
    lo, hi = min(ys), max(ys)
    lo, hi = lo - 6, hi + 6
    W, H = 600, 150
    L, R, T, B = 34, 8, 8, 20          # 左留白给刻度，底部留给时间轴
    span = max(1, 86400)

    def px(sec):  # noqa: E306
        return L + (W - L - R) * min(1, sec / span)

    def py(v):  # noqa: E306
        return H - B - (H - B - T) * (v - lo) / max(1, (hi - lo))

    path = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, ys))
    area = f"{px(xs[0]):.1f},{H - B:.1f} " + path + f" {px(xs[-1]):.1f},{H - B:.1f}"
    ticks_y = [lo + (hi - lo) * f for f in (0.12, 0.5, 0.88)]
    grid = "".join(
        f'<line x1="{L}" x2="{W-R}" y1="{py(v):.1f}" y2="{py(v):.1f}" stroke="#eef0f3"/>'
        f'<text x="{L-5}" y="{py(v)+3:.1f}" font-size="9" fill="#9aa1ab" text-anchor="end">{int(round(v))}</text>'
        for v in ticks_y
    )
    end_txt = datetime.fromtimestamp(xs[-1] + day0).strftime("%H:%M")
    ticks = "".join(
        f'<text x="{px(h*3600):.0f}" y="{H-1}" font-size="9" fill="#9aa1ab" text-anchor="middle">{h:02d}:00</text>'
        for h in (0, 6, 12, 18, 24)
    )
    return f"""<svg viewBox="0 0 {W} {H+10}" role="img" aria-label="今日心率曲线">
{grid}
<polygon points="{area}" fill="#2563eb" opacity="0.10"/>
<polyline points="{path}" fill="none" stroke="#2563eb" stroke-width="1.6" stroke-linejoin="round"/>
{ticks}
</svg>
<div class="legend"><span>共 {len(pts)} 点｜最低 {min(ys)}｜最高 {max(ys)} bpm｜云端数据截至 {end_txt}</span></div>"""


def _sport_name(w: dict) -> str:
    if w.get("sport"):
        return str(w["sport"])
    code = w.get("source_sport_code")
    if code in SPORT_CODE_ZH:
        return SPORT_CODE_ZH[code]
    return f"运动#{code}" if code is not None else "运动"


def _vlabel(v: int) -> str:
    if v >= 10000:
        return f"{v/1000:.0f}k"
    if v >= 1000:
        return f"{v/1000:.1f}k".replace(".0k", "k")
    return str(v)


def _steps_bars(rows: list[dict]) -> str:
    if not rows:
        return '<p class="empty">暂无步数数据。</p>'
    W, H, PAD = 600, 150, 10
    n = len(rows)
    slot = (W - 2 * PAD) / n
    barw = slot * 0.62
    top = max(1, max(r.get("steps") or 0 for r in rows))
    out = []
    for i, r in enumerate(rows):
        v = r.get("steps") or 0
        h = (H - 34) * v / top
        x = PAD + i * slot + (slot - barw) / 2
        y = H - 20 - h
        color = "#2563eb" if i == n - 1 else "#93aeeb"
        lab = (r.get("date") or "")[5:].replace("-", "/")
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{barw:.1f}" height="{h:.1f}" rx="4" fill="{color}"/>'
            f'<text x="{x+barw/2:.1f}" y="{y-5:.1f}" font-size="10" fill="#4b5563" text-anchor="middle">{v//1000}k</text>'
            f'<text x="{x+barw/2:.1f}" y="{H-6}" font-size="10" fill="#9aa1ab" text-anchor="middle">{lab}</text>'
        )
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="近 7 天步数">' + "".join(out) + "</svg>"


def _sleep_timeline(records: list[dict]) -> str:
    """records = sleep 域的记录（每条含 sessions[]，session 里才是 stages[]）。"""
    stages = []
    spans = []
    for rec in records:
        for sess in rec.get("sessions") or []:
            st = sess.get("stages") or []
            if st:
                stages += st
                spans.append((sess.get("start_epoch_s"), sess.get("end_epoch_s"), len(st)))
    if not stages:
        return '<p class="empty">这一晚没有阶段时间线（可能未戴或未同步）。</p>'
    t0 = min(s["start_epoch_s"] for s in stages)
    t1 = max(s["end_epoch_s"] for s in stages)
    span = max(1, t1 - t0)
    W, H = 600, 26
    out = []
    for st in stages:
        x = W * (st["start_epoch_s"] - t0) / span
        w = max(1.0, W * (st["end_epoch_s"] - st["start_epoch_s"]) / span)
        c = STAGE_COLORS.get(st.get("stage", "unknown"), "#adb5bd")
        out.append(f'<rect x="{x:.1f}" y="4" width="{w:.1f}" height="{H-12}" fill="{c}"/>')
    legend = "".join(
        f'<span><i style="background:{c}"></i>{STAGE_ZH[k]}</span>' for k, c in STAGE_COLORS.items() if k != "unknown"
    )
    return (
        f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" aria-label="睡眠阶段">'
        + "".join(out)
        + "</svg>"
        + f'<div class="legend"><span>{_fmt_hm(t0)} → {_fmt_hm(t1)}</span>{legend}</div>'
    )


# ---------------------------------------------------------------- 页面

def render(date: str, last_sync_at, view: dict, hr_points: list[dict],
           steps_7d: list[dict], sleeps: list[dict], workouts: list[dict],
           token: str = "", version: str = "mi-sync") -> str:
    steps = view.get("steps") or {}
    hr = view.get("heart_rate") or {}
    spo2 = view.get("spo2") or {}
    stress = view.get("stress") or {}
    act = view.get("activity") or {}
    cons = view.get("consumption") or {}
    weight = view.get("weight") or {}
    hr_d = hr.get("daily") or {}
    sp_d = spo2.get("daily") or {}

    def card(k, v, u="", s=""):
        return (f'<div class="card"><div class="k">{k}</div>'
                f'<div class="v">{v}<span class="u">{u}</span></div>'
                f'{"<div class=s>" + s + "</div>" if s else ""}</div>')

    cards = "".join([
        card("步数", steps.get("steps", "—"), "步",
             f'{steps.get("distance_m", 0) and round(steps["distance_m"]/1000, 2)} km' if steps.get("distance_m") else ""),
        card("活动卡路里", int(act.get("active_kcal") or (cons.get("active_kcal") or 0)), "kcal",
             f'总计 {int(cons.get("total_kcal") or 0)} kcal' if cons.get("total_kcal") else ""),
        card("心率", hr_d.get("avg_bpm", "—"), "bpm",
             f'静息 {hr_d.get("resting_bpm","—")}｜{hr_d.get("min_bpm","—")}–{hr_d.get("max_bpm","—")}'),
        card("血氧", sp_d.get("avg_spo2_pct", "—"), "%",
             f'{sp_d.get("min_spo2_pct","—")}–{sp_d.get("max_spo2_pct","—")}%' if sp_d else ""),
        card("压力", stress.get("avg_stress_level", "—"), "",
             f'放松 {stress.get("relaxed_min","—")} 分' if stress else ""),
        card("体重", weight.get("weight_kg", "—"), "kg",
             f'BMI {weight.get("bmi","—")}' if weight.get("bmi") else ""),
    ])

    sleep_rows = []
    for s in sleeps:
        if not (s.get("asleep_min") or 0):
            continue
        h, m = divmod(int(s["asleep_min"]), 60)
        sleep_rows.append(
            f'<tr><td>{_esc(s.get("date"))}</td><td class="num">{h}h{m:02d}m</td>'
            f'<td class="num">{s.get("deep_min") or 0}</td><td class="num">{s.get("light_min") or 0}</td>'
            f'<td class="num">{s.get("rem_min") or 0}</td><td class="num">{s.get("awake_min") or 0}</td></tr>'
        )
    long_note = ""
    if any((s.get("asleep_min") or 0) > 720 for s in sleeps):
        long_note = ('<p class="empty" style="margin-top:8px">⚠️ 有一天睡眠超过 12 小时——'
                     '小米云常把「昨晚 + 当天小睡」合并成一条，属服务端统计口径，不是抓取错误。</p>')
    sleep_table = (
        '<table><thead><tr><th>日期</th><th class="num">总睡眠</th><th class="num">深睡</th>'
        '<th class="num">浅睡</th><th class="num">REM</th><th class="num">清醒</th></tr></thead>'
        f'<tbody>{"".join(sleep_rows)}</tbody></table>'
    ) if sleep_rows else '<p class="empty">暂无睡眠记录。</p>'

    w_rows = "".join(
        f'<tr><td>{_fmt_hm(w.get("start_epoch_s"))}</td>'
        f'<td><span class="tag">{_esc(_sport_name(w))}</span></td>'
        f'<td class="num">{((w.get("duration_s") or 0)//60)} 分</td>'
        f'<td class="num">{round((w.get("distance_m") or 0)/1000, 2)} km</td>'
        f'<td class="num">{w.get("avg_hr_bpm") or "—"}</td>'
        f'<td class="num">{w.get("total_kcal") or w.get("active_kcal") or "—"}</td></tr>'
        for w in workouts
    )
    workout_table = (
        '<table><thead><tr><th>时间</th><th>类型</th><th class="num">时长</th><th class="num">距离</th>'
        '<th class="num">均心率</th><th class="num">kcal</th></tr></thead>'
        f'<tbody>{w_rows}</tbody></table>'
    ) if w_rows else '<p class="empty">暂无运动记录。</p>'

    last = datetime.fromtimestamp(last_sync_at).strftime("%m-%d %H:%M") if last_sync_at else "尚未同步"
    tok_js = f"'{token}'" if token else "''"

    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>小米运动健康 · 看板</title>
<style>{CSS}</style>
<div class="wrap">
<header>
  <div>
    <h1>今日 · {date}</h1>
    <div class="meta">上次同步 {last} · {version}</div>
  </div>
  <button id="sync">立即同步</button>
</header>

<div class="cards">{cards}</div>

<div class="panel">
  <h2>心率（今日逐点）</h2>
  {_hr_chart(hr_points, date)}
</div>

<div class="panel">
  <h2>步数（近 7 天）</h2>
  {_steps_bars(steps_7d)}
</div>

<div class="panel">
  <h2>睡眠 · 最近一晚</h2>
  {_sleep_timeline(sleeps[:1])}
  <div style="margin-top:12px" class="scroll">{sleep_table}</div>{long_note}
</div>

<div class="panel">
  <h2>运动记录</h2>
  <div class="scroll">{workout_table}</div>
</div>

<footer>
  数据来自小米云（经 mi-sync 本地同步）。若数值比手环上旧，先打开一次<b>小米运动健康</b>让它把手环数据传上云。<br>
  <a href="/api/today?token={_esc(token)}">原始 JSON（api/today）</a> ·
  <a href="/api/export?token={_esc(token)}">全量导出</a>
</footer>
</div>
<script>
const TOKEN = {tok_js};
const btn = document.getElementById('sync');
btn.addEventListener('click', async () => {{
  btn.disabled = true; btn.textContent = '同步中…';
  try {{
    const r = await fetch('/api/sync?hot=1', {{headers: TOKEN ? {{'X-Auth-Token': TOKEN}} : {{}}}});
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || 'sync failed');
    btn.textContent = '已更新';
    setTimeout(() => location.reload(), 350);
  }} catch (e) {{
    btn.textContent = '失败：' + e.message;
    setTimeout(() => {{ btn.disabled = false; btn.textContent = '立即同步'; }}, 2500);
  }}
}});
</script>
</html>"""
