"""Web 控制台（参考 wyydl 的暗色侧边栏风格）。

页面本身是静态壳，不含数据；所有数据走 /api/*（有令牌时由浏览器带 X-Auth-Token）。
"""
from __future__ import annotations

PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="dark">
<title>mi-health · 小米运动健康 MCP</title>
<link rel="icon" type="image/png" href="__ICON__">
<style>
:root{
  --bg:#0d1210;--sidebar:#101613;--surface:#151c18;--surface-2:#1a231e;--surface-3:#202b25;
  --line:#2a3630;--line-strong:#3b4a43;--text:#f2f6f3;--text-2:#c7d2cc;--muted:#8f9e97;
  --accent:#e45f4d;--accent-2:#ff7a67;--teal:#4cc7a6;--amber:#e6b24a;--danger:#ef7468;--blue:#72a5dc;--purple:#a78bfa;
  --radius:8px;--shadow:0 16px 40px rgb(0 0 0 / .22);
  --ease:cubic-bezier(.22,.61,.36,1);
  --font:"Avenir Next","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.55 var(--font);
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
button,input,select,textarea{font:inherit}
button,a,summary{cursor:pointer}
a{color:var(--text);text-decoration:none}
button{border:0;background:none;color:inherit}
:focus-visible{outline:2px solid #9fd8ff;outline-offset:2px}
.icon{width:18px;height:18px;flex:none;stroke:currentColor;fill:none;stroke-width:1.8;
  stroke-linecap:round;stroke-linejoin:round}
.icon-sm{width:16px;height:16px}
.svg-sprite{position:absolute;width:0;height:0;overflow:hidden}
code{background:#0f1512;border:1px solid var(--line);border-radius:6px;padding:2px 6px;font-size:12px;word-break:break-all}
pre{background:#0f1512;border:1px solid var(--line);border-radius:8px;padding:12px;font-size:12px;overflow:auto;margin:8px 0 0;line-height:1.6}
.mono{font-family:"SFMono-Regular",Menlo,Consolas,monospace}

.app-shell{min-height:100vh;display:grid;grid-template-columns:232px minmax(0,1fr)}
.sidebar{position:sticky;top:0;height:100vh;background:var(--sidebar);border-right:1px solid var(--line);
  padding:22px 14px 18px;display:flex;flex-direction:column;z-index:30}
.brand{display:flex;align-items:center;gap:11px;padding:0 8px 24px;min-width:0}
.brand-mark{width:34px;height:34px;border-radius:8px;flex:none;display:block;object-fit:cover}
.brand-mark::before{content:"";position:absolute;left:9px;top:9px;width:4px;height:14px;border-radius:3px;background:#fff}
.brand-mark::after{content:"";position:absolute;left:14px;top:9px;width:10px;height:4px;border-radius:3px;background:#fff;
  box-shadow:0 10px 0 #fff}
.brand-title{font-weight:750;letter-spacing:.01em;white-space:nowrap}
.brand-sub{font-size:10px;color:var(--muted);letter-spacing:.08em;text-transform:uppercase}
.side-nav{display:grid;gap:5px}
.nav-btn{display:grid;grid-template-columns:22px 1fr auto;align-items:center;gap:10px;min-height:44px;
  border-radius:7px;padding:8px 10px;color:var(--muted);text-align:left;transition:background .16s var(--ease),color .16s var(--ease)}
.nav-btn:hover{background:var(--surface);color:var(--text)}
.nav-btn.active{background:var(--surface-2);color:var(--text);box-shadow:inset 3px 0 0 var(--accent)}
.nav-count{font:11px/1 "SFMono-Regular",Menlo,monospace;color:var(--muted)}
.side-footer{margin-top:auto;display:grid;gap:10px}
.side-status{border:1px solid var(--line);background:var(--surface);border-radius:var(--radius);padding:12px}
.side-status-row{display:flex;justify-content:space-between;gap:10px;font-size:12px;padding:4px 0}
.side-status-row span{color:var(--muted)}
.side-status-row b{text-align:right;font-weight:600}
.side-version{font:10px/1.2 "SFMono-Regular",Menlo,monospace;color:var(--muted);padding:0 8px}
.app-main{min-width:0;display:flex;flex-direction:column}

.topbar{position:sticky;top:0;z-index:20;min-height:74px;display:flex;align-items:center;gap:18px;
  padding:12px 28px;background:rgb(13 18 16 / .92);border-bottom:1px solid var(--line);
  -webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px)}
.page-title{min-width:0;margin-right:auto}
.page-title h1{font-size:20px;line-height:1.2;margin:0;font-weight:700}
.page-title p{font-size:12px;color:var(--muted);margin:5px 0 0}
.top-actions{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap;justify-content:flex-end}
.conn-chip{display:inline-flex;align-items:center;gap:7px;min-height:34px;padding:0 11px;border:1px solid var(--line);
  border-radius:999px;color:var(--muted);font-size:12px;white-space:nowrap}
.dot{width:8px;height:8px;border-radius:50%;background:var(--muted);flex:none}
.dot.ok{background:var(--teal)}.dot.bad{background:var(--danger)}.dot.run{background:var(--amber)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:38px;padding:0 13px;
  border:1px solid var(--line-strong);border-radius:7px;color:var(--text);background:var(--surface-2);font-weight:600;font-size:13px;
  transition:background .16s var(--ease),border-color .16s var(--ease),opacity .16s var(--ease)}
.btn:hover{background:var(--surface-3);border-color:#56675f}
.btn:active{opacity:.82}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:var(--accent-2);border-color:var(--accent-2)}
.btn.ghost{background:transparent}
.btn.small{min-height:34px;padding:0 10px;font-size:12px}
.btn.danger{border-color:#6b302b;color:#ffb4ab;background:#2a1715}
.content{padding:22px 28px 40px;display:grid;gap:18px;align-content:start;max-width:1600px;width:100%}
.view{display:grid;gap:18px;align-content:start}
.view-head{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap}
.view-head h2{font-size:18px;margin:0}
.view-head p{margin:4px 0 0;color:var(--muted);font-size:12px}
.hero{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(220px,.8fr);gap:22px;align-items:center;
  border:1px solid var(--line);border-radius:12px;padding:22px 24px;background:
  radial-gradient(1200px 200px at 0% 0%, rgb(228 95 77 / .14), transparent 60%), var(--surface)}
.eyebrow{font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--accent-2);font-weight:700}
.hero h2{font-size:24px;line-height:1.2;margin:8px 0 6px}
.hero p{margin:0;color:var(--text-2);font-size:13px}
.hero-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}
.hero-side{display:grid;gap:8px}
.hero-stat{display:flex;justify-content:space-between;gap:12px;font-size:12px;padding:6px 0;border-bottom:1px dashed var(--line)}
.hero-stat:last-child{border-bottom:0}
.hero-stat span{color:var(--muted)}
.hero-stat b{font-weight:600;text-align:right}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.kpi{border:1px solid var(--line);border-radius:10px;background:var(--surface);padding:12px 14px;min-width:0}
.kpi-label{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12px}
.kpi-value{font-size:24px;font-weight:700;letter-spacing:-.01em;margin-top:6px;font-variant-numeric:tabular-nums}
.kpi-value small{font-size:12px;color:var(--muted);font-weight:500;margin-left:3px}
.kpi-note{font-size:11px;color:var(--muted);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi.good .kpi-value{color:var(--teal)} .kpi.warn .kpi-value{color:var(--amber)} .kpi.bad .kpi-value{color:var(--danger)}
.dashboard-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
.surface{border:1px solid var(--line);border-radius:10px;background:var(--surface);min-width:0}
.surface-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:13px 16px;border-bottom:1px solid var(--line)}
.surface-head h3{margin:0;font-size:14px;font-weight:650}
.surface-head .meta{font-size:11px;color:var(--muted)}
.surface-body{padding:14px 16px}
.table-wrap{overflow:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--muted);font-size:11px;font-weight:600;letter-spacing:.03em;text-transform:uppercase}
tr:last-child td{border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-flex;align-items:center;gap:5px;font-size:11px;padding:2px 8px;border-radius:999px;border:1px solid var(--line);color:var(--text-2)}
.tag.ok{color:var(--teal);border-color:#234a3e} .tag.bad{color:var(--danger);border-color:#5c2a26}
.tag.warn{color:var(--amber);border-color:#554321} .tag.info{color:var(--blue);border-color:#2a4258}
.empty{color:var(--muted);font-size:12px;padding:10px 0}
.hint{font-size:12px;color:var(--muted);line-height:1.7}
.field{display:grid;gap:6px;margin-top:8px}
.field label{font-size:12px;color:var(--muted)}
input[type=text],input[type=password],select{min-height:38px;padding:8px 10px;border:1px solid var(--line-strong);border-radius:7px;background:#0f1512;color:var(--text);width:100%}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.grow{flex:1;min-width:160px}
.qr-layout{display:grid;grid-template-columns:minmax(200px,240px) minmax(0,1fr);gap:22px;align-items:start}
.qr-frame{width:220px;height:220px;border-radius:10px;background:#fff;display:flex;align-items:center;justify-content:center;overflow:hidden}
.qr-frame img{width:100%;height:100%;object-fit:contain}
.qr-placeholder{width:220px;height:220px;border-radius:10px;border:1px dashed var(--line-strong);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px;text-align:center;padding:12px;background:#0f1512}
.login-state{display:flex;align-items:center;gap:8px;font-size:13px;margin:2px 0 10px}
.insight-text{white-space:pre-wrap;line-height:1.85;font-size:13px;color:var(--text-2)}
.login-fallback{margin-top:10px;border:1px solid var(--line);border-radius:8px;padding:8px 10px;background:#0f1512}
.login-fallback summary{font-size:12px;color:var(--muted);cursor:pointer;user-select:none}
.login-fallback summary:hover{color:var(--text)}
.toast{position:fixed;right:18px;bottom:18px;z-index:99;background:var(--surface-2);border:1px solid var(--line-strong);
  border-radius:8px;padding:10px 14px;font-size:13px;box-shadow:var(--shadow);max-width:360px}
.toast.ok{border-color:#234a3e} .toast.bad{border-color:#5c2a26}
.gate{position:fixed;inset:0;background:rgb(13 18 16 / .94);z-index:80;display:flex;align-items:center;justify-content:center;padding:20px}
.gate-card{width:min(420px,100%);background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:22px}
.gate-card h2{margin:0 0 6px;font-size:17px}
.gate-card p{margin:0 0 12px;color:var(--muted);font-size:12px;line-height:1.7}
.footer-note{color:var(--muted);font-size:11px;padding:0 2px}
.mobile-nav{display:none}
@media (max-width:860px){
  .app-shell{grid-template-columns:1fr}
  .sidebar{display:none}
  .topbar{padding:10px 14px;gap:10px;min-height:64px}
  .content{padding:14px 14px 84px}
  .hero{grid-template-columns:1fr}
  .qr-layout{grid-template-columns:1fr;justify-items:center}
  .mobile-nav{display:grid;grid-template-columns:repeat(4,1fr);position:fixed;left:0;right:0;bottom:0;z-index:40;
    background:rgb(16 22 19 / .96);border-top:1px solid var(--line);padding:6px 4px 10px;-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px)}
  .mobile-nav button{display:grid;justify-items:center;gap:3px;font-size:10px;color:var(--muted);padding:5px 0}
  .mobile-nav button.active{color:var(--text)}
}
</style>
</head>
<body>
<svg class="svg-sprite" aria-hidden="true">
  <symbol id="i-overview" viewBox="0 0 24 24"><path d="M3 10.5 12 3l9 7.5V21H3z"/><path d="M9 21v-7h6v7"/></symbol>
  <symbol id="i-login" viewBox="0 0 24 24"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><path d="m10 17 5-5-5-5"/><path d="M15 12H3"/></symbol>
  <symbol id="i-data" viewBox="0 0 24 24"><path d="M4 19V5"/><path d="M4 19h16"/><path d="m7 15 4-5 3 3 5-7"/></symbol>
  <symbol id="i-sync" viewBox="0 0 24 24"><path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M18.5 9a7 7 0 0 0-12-2L4 11"/><path d="M5.5 15a7 7 0 0 0 12 2l2.5-4"/></symbol>
  <symbol id="i-mcp" viewBox="0 0 24 24"><rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/><path d="M11 7.5h4a2 2 0 0 1 2 2V13"/><path d="M13 16.5h-4a2 2 0 0 1-2-2V11"/></symbol>
  <symbol id="i-settings" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.03 1.56V21h-4v-.09a1.7 1.7 0 0 0-1.03-1.56 1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.6 15 1.7 1.7 0 0 0 3 14H3v-4h.09A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.6 1.7 1.7 0 0 0 10 3V3h4v.09A1.7 1.7 0 0 0 15 4.6a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.4 9 1.7 1.7 0 0 0 21 10h.09v4H21a1.7 1.7 0 0 0-1.6 1Z"/></symbol>
  <symbol id="i-check" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></symbol>
  <symbol id="i-alert" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 17h.01"/></symbol>
  <symbol id="i-activity" viewBox="0 0 24 24"><path d="M3 12h4l2-7 4 14 2-7h6"/></symbol>
  <symbol id="i-copy" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></symbol>
  <symbol id="i-refresh" viewBox="0 0 24 24"><path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M18.5 9A7 7 0 0 0 6 7L4 11"/><path d="M5.5 15A7 7 0 0 0 18 17l2-4"/></symbol>
  <symbol id="i-key" viewBox="0 0 24 24"><circle cx="8" cy="15" r="4"/><path d="m11 12 9-9"/><path d="m16 7 3 3"/><path d="m13 10 2 2"/></symbol>
</svg>

<div class="app-shell">
  <aside class="sidebar">
    <div class="brand">
      <img class="brand-mark" src="__ICON__" alt="" aria-hidden="true">
      <div><div class="brand-title">mi-health</div><div class="brand-sub">Mi Fitness MCP</div></div>
    </div>
    <nav class="side-nav" aria-label="主导航">
      <button class="nav-btn active" data-route="overview"><svg class="icon"><use href="#i-overview"/></svg><span>概览</span></button>
      <button class="nav-btn" data-route="login"><svg class="icon"><use href="#i-login"/></svg><span>扫码登录</span></button>
      <button class="nav-btn" data-route="data"><svg class="icon"><use href="#i-data"/></svg><span>数据</span></button>
      <button class="nav-btn" data-route="sync"><svg class="icon"><use href="#i-sync"/></svg><span>同步</span></button>
      <button class="nav-btn" data-route="mcp"><svg class="icon"><use href="#i-mcp"/></svg><span>接入 MCP</span></button>
      <button class="nav-btn" data-route="settings"><svg class="icon"><use href="#i-settings"/></svg><span>设置</span></button>
    </nav>
    <div class="side-footer">
      <div class="side-status">
        <div class="side-status-row"><span>登录态</span><b id="sideLogin">检测中</b></div>
        <div class="side-status-row"><span>上次同步</span><b id="sideSync">-</b></div>
        <div class="side-status-row"><span>访问令牌</span><b id="sideToken">-</b></div>
      </div>
      <div class="side-version"><span id="sideVersion">mi-health-mcp</span></div>
    </div>
  </aside>

  <div class="app-main">
    <header class="topbar">
      <div class="page-title"><h1 id="pageTitle">概览</h1><p id="pageSubtitle">今日健康数据、同步状态与登录态</p></div>
      <div class="top-actions">
        <span class="conn-chip"><span class="dot" id="topDot"></span><span id="topConnection">正在连接</span></span>
        <button class="btn primary" id="btnSync"><svg class="icon icon-sm"><use href="#i-sync"/></svg><span>立即同步</span></button>
        <button class="btn" id="btnLogin"><svg class="icon icon-sm"><use href="#i-login"/></svg><span>扫码登录</span></button>
      </div>
    </header>

    <main class="content">
      <!-- 概览 -->
      <section class="view" id="view-overview">
        <section class="hero">
          <div>
            <div class="eyebrow">Mi Fitness · MCP</div>
            <h2 id="heroTitle">正在读取状态…</h2>
            <p id="heroCopy">面板正在连接后台服务。</p>
            <div class="hero-actions">
              <button class="btn primary" id="btnHeroSync"><svg class="icon icon-sm"><use href="#i-sync"/></svg>全量同步</button>
              <button class="btn" id="btnHeroLogin"><svg class="icon icon-sm"><use href="#i-login"/></svg>扫码登录</button>
              <button class="btn ghost" id="btnInsight"><svg class="icon icon-sm"><use href="#i-activity"/></svg>AI 周报</button>
            </div>
          </div>
          <div class="hero-side">
            <div class="hero-stat"><span>登录态</span><b id="heroLogin">-</b></div>
            <div class="hero-stat"><span>上次同步</span><b id="heroSync">-</b></div>
            <div class="hero-stat"><span>定时同步</span><b id="heroSched">-</b></div>
            <div class="hero-stat"><span>AI 分析</span><b id="heroAi">-</b></div>
          </div>
        </section>

        <div class="kpi-grid" id="kpiGrid">
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-activity"/></svg>步数</div><div class="kpi-value" id="kSteps">-</div><div class="kpi-note">今日</div></article>
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-activity"/></svg>活动消耗</div><div class="kpi-value" id="kActive">-</div><div class="kpi-note">kcal</div></article>
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-check"/></svg>摄入</div><div class="kpi-value" id="kIntake">-</div><div class="kpi-note" id="kIntakeNote">未记食物</div></article>
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-alert"/></svg>能量缺口</div><div class="kpi-value" id="kDeficit">-</div><div class="kpi-note" id="kDeficitNote">-</div></article>
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-overview"/></svg>睡眠</div><div class="kpi-value" id="kSleep">-</div><div class="kpi-note" id="kSleepNote">-</div></article>
          <article class="kpi"><div class="kpi-label"><svg class="icon icon-sm"><use href="#i-activity"/></svg>体重</div><div class="kpi-value" id="kWeight">-</div><div class="kpi-note" id="kWeightNote">-</div></article>
        </div>

        <div class="dashboard-grid">
          <section class="surface">
            <div class="surface-head"><h3>最近 7 天</h3><span class="meta" id="daysMeta">-</span></div>
            <div class="table-wrap"><table id="daysTable"></table></div>
          </section>
          <section class="surface">
            <div class="surface-head"><h3>今日明细</h3><span class="meta" id="todayMeta">-</span></div>
            <div class="surface-body" id="todayDetail"></div>
          </section>
        </div>

        <div class="dashboard-grid">
          <section class="surface">
            <div class="surface-head"><h3>最近运动</h3><span class="meta" id="workoutsMeta">-</span></div>
            <div class="table-wrap"><table id="workoutsTable"></table></div>
          </section>
          <section class="surface">
            <div class="surface-head"><h3>AI 周报</h3><span class="meta" id="insightMeta">-</span></div>
            <div class="surface-body">
              <div class="insight-text" id="insightText">点「AI 周报」生成。</div>
            </div>
          </section>
        </div>
      </section>

      <!-- 扫码登录 -->
      <section class="view" id="view-login" hidden>
        <div class="view-head"><div><h2>扫码登录</h2><p>用<b>已登录小米账号的「米家」App</b>扫描二维码，并在手机上确认登录（小米账号 App / 系统扫一扫同理，均需已登录该账号）。</p></div></div>
        <section class="surface">
          <div class="surface-head"><h3>小米账号</h3><span class="meta" id="loginMeta">-</span></div>
          <div class="surface-body">
            <div class="qr-layout">
              <div id="qrWrap"><div class="qr-placeholder">未登录。点右侧「生成二维码」。</div></div>
              <div>
                <div class="login-state"><span class="dot" id="loginDot"></span><b id="loginState">检测中</b></div>
                <div class="row">
                  <button class="btn primary" id="btnQrStart"><svg class="icon icon-sm"><use href="#i-login"/></svg>生成二维码</button>
                  <button class="btn" id="btnQrCancel" hidden>取消</button>
                </div>
                <div class="hint" id="loginMsg" style="margin-top:10px"></div>
                <div id="loginLink"></div>
                <div class="hint" style="margin-top:12px"><b>扫码要求</b>：手机上的 <b>米家 App 必须已登录你的小米账号</b>（同一个账号）；同样已登录该账号的<b>小米账号 App / 系统扫一扫</b>也可以。<b>小米运动健康 App 的「扫一扫」不识别此码</b>；未登录小米账号的扫码工具只会跳到登录页或提示失败。<br>二维码约 2 分钟有效，过期后自动换新码（旧码/旧链接随即失效）。登录成功后会话保存在本机，面板与 MCP 共用，无需重复登录。</div>
              </div>
            </div>
          </div>
        </section>
      </section>

      <!-- 数据 -->
      <section class="view" id="view-data" hidden>
        <div class="view-head"><div><h2>数据</h2><p>体重、运动、睡眠与每日汇总。数据来自本地 SQLite。</p></div>
          <div class="view-actions"><button class="btn" id="btnDataRefresh"><svg class="icon icon-sm"><use href="#i-refresh"/></svg>刷新</button></div></div>
        <section class="surface">
          <div class="surface-head"><h3>体重记录</h3><span class="meta" id="weightMeta">-</span></div>
          <div class="table-wrap"><table id="weightTable"></table></div>
        </section>
        <section class="surface">
          <div class="surface-head"><h3>运动记录</h3><span class="meta" id="allWorkoutsMeta">-</span></div>
          <div class="table-wrap"><table id="allWorkoutsTable"></table></div>
        </section>
        <section class="surface">
          <div class="surface-head"><h3>睡眠</h3><span class="meta" id="sleepMeta">-</span></div>
          <div class="table-wrap"><table id="sleepTable"></table></div>
        </section>
      </section>

      <!-- 同步 -->
      <section class="view" id="view-sync" hidden>
        <div class="view-head"><div><h2>同步</h2><p>从小米云拉取数据到本地 SQLite。全量包含心率日汇总、压力、体重、运动。</p></div></div>
        <section class="surface">
          <div class="surface-head"><h3>手动同步</h3><span class="meta" id="syncMeta">-</span></div>
          <div class="surface-body">
            <div class="row">
              <button class="btn primary" id="btnSyncFull"><svg class="icon icon-sm"><use href="#i-sync"/></svg>全量同步（约 10s）</button>
              <button class="btn" id="btnSyncHot"><svg class="icon icon-sm"><use href="#i-sync"/></svg>热域同步（约 4s）</button>
              <span class="hint" id="syncMsg"></span>
            </div>
          </div>
        </section>
        <section class="surface">
          <div class="surface-head"><h3>各数据域</h3><span class="meta" id="domMeta">-</span></div>
          <div class="table-wrap"><table id="domTable"></table></div>
        </section>
      </section>

      <!-- 接入 MCP -->
      <section class="view" id="view-mcp" hidden>
        <div class="view-head"><div><h2>接入 MCP</h2><p>Hermes Agent 或任意 stdio MCP 客户端可直接使用这些工具。</p></div></div>
        <section class="surface">
          <div class="surface-head"><h3>客户端配置</h3><span class="meta">stdio</span></div>
          <div class="surface-body">
            <pre id="mcpConfig">加载中…</pre>
            <div class="row" style="margin-top:10px"><button class="btn" id="btnCopyMcp"><svg class="icon icon-sm"><use href="#i-copy"/></svg>复制配置</button></div>
            <div class="hint" style="margin-top:12px">Hermes：把 <code>command</code>/<code>args</code> 换成实际路径（venv-mcp 的 python + app/mcp_server.py），<code>env</code> 里的地址与令牌按你的部署填写。也可以用 <code>hermes mcp add</code>。</div>
          </div>
        </section>
        <section class="surface">
          <div class="surface-head"><h3>可用工具</h3><span class="meta">11 个</span></div>
          <div class="table-wrap"><table>
            <tr><th>工具</th><th>说明</th></tr>
            <tr><td><code>health_today</code></td><td>今日快照 + TDEE / 缺口 / 安全上限</td></tr>
            <tr><td><code>health_days</code></td><td>最近 N 天逐日汇总</td></tr>
            <tr><td><code>health_weights</code></td><td>体重历史</td></tr>
            <tr><td><code>health_workouts</code></td><td>运动记录（days=0 全部，limit 默认 100）</td></tr>
            <tr><td><code>health_sleep</code></td><td>睡眠时长与分期</td></tr>
            <tr><td><code>health_insight</code></td><td>AI 周报 / 追问</td></tr>
            <tr><td><code>health_sync</code></td><td>触发小米云同步</td></tr>
            <tr><td><code>food_estimate</code></td><td>文字估热量</td></tr>
            <tr><td><code>log_meal</code> / <code>log_weight</code> / <code>intake_list</code></td><td>记一餐 / 记体重 / 摄入明细</td></tr>
          </table></div>
        </section>
      </section>

      <!-- 设置 -->
      <section class="view" id="view-settings" hidden>
        <div class="view-head"><div><h2>设置</h2><p>访问令牌与运行信息。</p></div></div>
        <section class="surface">
          <div class="surface-head"><h3>访问令牌</h3><span class="meta" id="tokenMeta">-</span></div>
          <div class="surface-body">
            <div class="hint">令牌用于保护 <code>/api/*</code> 与面板数据。首次安装默认<b>局域网免令牌</b>；设置后浏览器会记住，MCP 端在 <code>MI_SYNC_TOKEN</code> 里填同一个值。</div>
            <div class="row" style="margin-top:12px">
              <input type="text" id="tokenValue" class="grow mono" placeholder="当前令牌（设置后显示）" readonly>
              <button class="btn" id="btnTokenShow"><svg class="icon icon-sm"><use href="#i-key"/></svg>显示</button>
              <button class="btn" id="btnTokenCopy"><svg class="icon icon-sm"><use href="#i-copy"/></svg>复制</button>
            </div>
            <div class="row" style="margin-top:10px">
              <button class="btn primary" id="btnTokenGen">随机生成并启用</button>
              <button class="btn danger" id="btnTokenClear">清除令牌（改为免令牌）</button>
            </div>
            <div class="hint" style="margin-top:10px" id="tokenMsg"></div>
          </div>
        </section>
        <section class="surface">
          <div class="surface-head"><h3>运行信息</h3><span class="meta" id="verMeta">-</span></div>
          <div class="surface-body" id="infoBody"></div>
        </section>
      </section>
    </main>

    <nav class="mobile-nav" aria-label="移动端导航">
      <button class="nav-btn active" data-route="overview"><svg class="icon icon-sm"><use href="#i-overview"/></svg><span>概览</span></button>
      <button class="nav-btn" data-route="login"><svg class="icon icon-sm"><use href="#i-login"/></svg><span>登录</span></button>
      <button class="nav-btn" data-route="sync"><svg class="icon icon-sm"><use href="#i-sync"/></svg><span>同步</span></button>
      <button class="nav-btn" data-route="settings"><svg class="icon icon-sm"><use href="#i-settings"/></svg><span>设置</span></button>
    </nav>
  </div>
</div>

<div class="gate" id="gate" hidden>
  <div class="gate-card">
    <h2>需要访问令牌</h2>
    <p>这个实例设置了 <code>MI_SYNC_TOKEN</code>。请输入令牌（在应用数据目录的 <code>.env</code> 里，或安装时填写的值）。</p>
    <div class="field"><label>X-Auth-Token</label><input type="password" id="gateToken" placeholder="粘贴令牌"></div>
    <div class="row" style="margin-top:12px"><button class="btn primary" id="gateSave">进入控制台</button><span class="hint" id="gateMsg"></span></div>
  </div>
</div>
<div class="toast" id="toast" hidden></div>

<script>
const $ = id => document.getElementById(id);
const LS = 'mi_health_token';
let TOKEN = new URLSearchParams(location.search).get('token') || localStorage.getItem(LS) || '';
let lastData = null, loginTimer = null, loginQrUrl = '', SERVER_TOKEN = '';
const BASE = "__BASE__";
const U = p => BASE + p;
const fmt0 = n => (n==null||isNaN(n)) ? '—' : Math.round(n).toLocaleString();
const fmt1 = n => (n==null||isNaN(n)) ? '—' : (+n).toFixed(1);
const dt = ts => ts ? new Date(ts*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}) : '—';

function toast(msg, kind='ok'){
  const t = $('toast'); t.textContent = msg; t.className = 'toast ' + kind; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(()=>{ t.hidden = true; }, 2600);
}
function setToken(t){ TOKEN = t || ''; if (TOKEN) localStorage.setItem(LS, TOKEN); else localStorage.removeItem(LS); }
async function api(path, opt={}){
  const r = await fetch(U(path), {...opt, headers: {...(TOKEN?{'X-Auth-Token':TOKEN}:{}), ...(opt.headers||{})}});
  if (r.status === 401) { showGate(true); throw new Error('401'); }
  if (!r.ok) { let m='HTTP '+r.status; try { const j=await r.json(); if (j.error) m = j.error; } catch(e){} throw new Error(m); }
  return r.json();
}

function showGate(v){ $('gate').hidden = !v; if (v) setTimeout(()=>$('gateToken').focus(), 50); }

/* ---------- 路由 ---------- */
const TITLES = {
  overview:['概览','今日健康数据、同步状态与登录态'],
  login:['扫码登录','用小米运动健康扫码授权'],
  data:['数据','体重、运动、睡眠与每日汇总'],
  sync:['同步','从小米云拉取到本地 SQLite'],
  mcp:['接入 MCP','Hermes Agent / 其他 MCP 客户端'],
  settings:['设置','访问令牌与运行信息'],
};
function route(){
  const r = (location.hash || '#overview').slice(1);
  const name = TITLES[r] ? r : 'overview';
  document.querySelectorAll('.view').forEach(v => v.hidden = (v.id !== 'view-' + name));
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.toggle('active', b.dataset.route === name));
  $('pageTitle').textContent = TITLES[name][0];
  $('pageSubtitle').textContent = TITLES[name][1];
  if (name === 'login') refreshLogin();
  if (name === 'data') loadData();
  if (name === 'settings') refreshToken();
  if (name === 'mcp') renderMcp();
}
window.addEventListener('hashchange', route);
// 左侧/底部导航点击 → 切路由（之前漏了这一步，导致菜单点不动）
document.querySelectorAll('.nav-btn').forEach(b => b.addEventListener('click', () => {
  const r = b.dataset.route;
  if (!r) return;
  if (location.hash !== '#' + r) location.hash = '#' + r;
  else route();
}));

/* ---------- 数据渲染 ---------- */
function renderAll(d){
  lastData = d;
  const st = d.status || {}, t = d.today || {};
  const steps = t.steps || {}, c = t.consumption || {}, act = t.activity || {};
  const sl = (t.sleep||[])[0] || {};
  const intake = (t.intake||{}).kcal || 0;
  const tdee = (c.resting_kcal||0) + (c.active_kcal||0);
  const deficit = (intake>0 && tdee>0) ? Math.round(tdee - intake) : null;

  // 侧栏 + hero
  const logged = !!st.logged_in;
  $('sideLogin').textContent = logged ? '已登录' : '未登录';
  $('sideLogin').style.color = logged ? 'var(--teal)' : 'var(--danger)';
  $('sideSync').textContent = st.last_sync_at ? dt(st.last_sync_at) : '从未';
  $('sideToken').textContent = st.requires_token ? '已设置' : '免令牌';
  $('heroLogin').textContent = logged ? '已登录' : '未登录';
  $('heroSync').textContent = st.last_sync_at ? dt(st.last_sync_at) : '从未';
  $('heroSched').textContent = (d.scheduler_min ? '每 ' + d.scheduler_min + ' 分钟' : '关闭');
  $('heroAi').textContent = (st.ai && st.ai.configured) ? (st.ai.model || '已配置') : '未配置';
  $('heroTitle').textContent = logged ? '数据已就绪，随时可同步' : '还没有登录小米账号';
  $('heroCopy').textContent = logged
    ? '最近同步 ' + (st.last_sync_at ? dt(st.last_sync_at) : '从未') + '，共 ' + (d.total_records || 0).toLocaleString() + ' 条记录。'
    : '点「扫码登录」用已登录小米账号的「米家」扫码授权一次（小米账号 App / 系统扫一扫同理），之后 MCP 与面板共用同一份会话。';
  $('topConnection').textContent = '已连接';
  $('topDot').className = 'dot ok';

  // KPI
  $('kSteps').innerHTML = fmt0(steps.steps) + '<small>步</small>';
  $('kActive').innerHTML = fmt0(act.active_kcal ?? c.active_kcal) + '<small>kcal</small>';
  $('kIntake').innerHTML = intake ? fmt0(intake) + '<small>kcal</small>' : '—<small>kcal</small>';
  $('kIntakeNote').textContent = intake ? (t.intake.count + ' 条记录') : '未记食物';
  $('kDeficit').innerHTML = deficit==null ? '—<small>kcal</small>' : fmt0(deficit) + '<small>kcal</small>';
  const kd = $('kDeficit').parentElement; kd.classList.remove('good','warn','bad');
  if (deficit != null) {
    if (deficit < 0) { kd.classList.add('bad'); $('kDeficitNote').textContent = '吃超了'; }
    else if (deficit < 400) { kd.classList.add('warn'); $('kDeficitNote').textContent = '缺口不足'; }
    else if (deficit <= tdee*0.25) { kd.classList.add('good'); $('kDeficitNote').textContent = '达标（目标 500）'; }
    else { kd.classList.add('bad'); $('kDeficitNote').textContent = '超安全上限'; }
  } else $('kDeficitNote').textContent = '先记食物';
  $('kSleep').innerHTML = sl.asleep_min ? ((sl.asleep_min/60|0) + 'h' + String(sl.asleep_min%60).padStart(2,'0')) + '<small></small>' : '—';
  $('kSleepNote').textContent = sl.deep_min!=null ? ('深睡 ' + sl.deep_min + ' 分') : '—';
  const w = d.latest_weight;
  $('kWeight').innerHTML = w ? fmt1(w.kg) + '<small>kg</small>' : '—';
  $('kWeightNote').textContent = w ? ('BMI ' + (w.bmi!=null ? fmt1(w.bmi) : '—')) : '暂无';

  // 今日明细
  const hr = t.heart_rate || {}, sp = t.spo2 || {}, stress = t.stress || {};
  const rows = [
    ['静息代谢', fmt0(c.resting_kcal) + ' kcal'],
    ['活动消耗', fmt0(act.active_kcal ?? c.active_kcal) + ' kcal'],
    ['总消耗', fmt0(tdee) + ' kcal'],
    ['静息心率', hr.daily ? (hr.daily.resting_bpm + ' bpm') : '—'],
    ['心率区间', hr.daily ? (hr.daily.min_bpm + '–' + hr.daily.max_bpm + ' bpm') : '—'],
    ['血氧', sp.daily ? (sp.daily.avg_spo2_pct + '%') : '—'],
    ['压力', stress.avg_stress_level!=null ? (stress.avg_stress_level + '（放松 ' + (stress.relaxed_min||0) + ' 分）') : '—'],
    ['今日运动', (t.workouts_today||[]).length ? ((t.workouts_today||[]).length + ' 次') : '无'],
  ];
  $('todayDetail').innerHTML = rows.map(([k,v]) => `<div class="hero-stat"><span>${k}</span><b>${v}</b></div>`).join('');
  $('todayMeta').textContent = t.date || '';

  // 7 天表
  const days = d.days || [];
  $('daysMeta').textContent = days.length ? (days[0].date + ' ~ ' + days[days.length-1].date) : '暂无';
  $('daysTable').innerHTML = '<tr><th>日期</th><th class="num">步数</th><th class="num">活动</th><th class="num">摄入</th><th class="num">睡眠</th><th class="num">体重</th></tr>' +
    (days.length ? days.slice().reverse().map(x => `<tr><td>${x.date.slice(5)}</td><td class="num">${fmt0(x.steps)}</td><td class="num">${fmt0(x.active_kcal)}</td><td class="num">${x.intake_kcal?fmt0(x.intake_kcal):'—'}</td><td class="num">${x.sleep_min?((x.sleep_min/60|0)+'h'+String(x.sleep_min%60).padStart(2,'0')):'—'}</td><td class="num">${x.weight_kg?fmt1(x.weight_kg):'—'}</td></tr>`).join('') : '<tr><td colspan="6" class="empty">暂无数据</td></tr>');

  // 最近运动
  const wks = d.workouts || [];
  $('workoutsMeta').textContent = wks.length ? ('共 ' + (d.workouts_total||wks.length) + ' 条') : '暂无';
  $('workoutsTable').innerHTML = '<tr><th>日期</th><th>类型</th><th class="num">时长</th><th class="num">距离</th><th class="num">均心率</th><th class="num">消耗</th></tr>' +
    (wks.length ? wks.slice(0, 8).map(x => `<tr><td>${(x.date||'').slice(5)}</td><td><span class="tag info">${x.sport||'—'}</span></td><td class="num">${x.minutes} 分</td><td class="num">${fmt1(x.distance_km)} km</td><td class="num">${x.avg_hr??'—'}</td><td class="num">${x.kcal??'—'}</td></tr>`).join('') : '<tr><td colspan="6" class="empty">暂无运动记录</td></tr>');

  // 同步域
  const doms = st.domains || {};
  $('domMeta').textContent = Object.keys(doms).length + ' 个域';
  $('domTable').innerHTML = '<tr><th>数据域</th><th class="num">条数</th><th class="num">最后同步</th></tr>' +
    Object.entries(doms).map(([k,v]) => `<tr><td>${v.label||k}</td><td class="num">${(v.count||0).toLocaleString()}</td><td class="num">${v.last?dt(v.last):'—'}</td></tr>`).join('');
  $('syncMeta').textContent = st.last_sync_at ? ('上次 ' + dt(st.last_sync_at)) : '从未同步';
  $('sideVersion').textContent = 'mi-health-mcp ' + (d.version || '');

  // 设置里的信息
  $('verMeta').textContent = 'v' + (d.version || '');
  $('infoBody').innerHTML = [
    ['版本', d.version || '—'],
    ['数据库', d.db_path || '—'],
    ['定时同步', d.scheduler_min ? ('每 ' + d.scheduler_min + ' 分钟') : '关闭'],
    ['AI 模型', (st.ai && st.ai.configured) ? (st.ai.model || '已配置') : '未配置'],
    ['登录态', logged ? '已登录' : '未登录'],
    ['访问令牌', st.requires_token ? '已设置' : '未设置（局域网免令牌）'],
  ].map(([k,v]) => `<div class="hero-stat"><span>${k}</span><b class="mono" style="font-size:12px">${v}</b></div>`).join('');
}

async function loadAll(){
  try {
    const d = await api('/api/panel/data');
    renderAll(d);
    try { const tr = await api('/api/token'); SERVER_TOKEN = tr.token || ''; } catch(e) {}
    renderMcp(d);
  } catch(e) {
    if (String(e.message) !== '401') { $('topConnection').textContent = '连接失败'; $('topDot').className = 'dot bad'; }
  }
}
async function loadData(){
  try {
    const d = await api('/api/panel/data'); lastData = d; renderAll(d);
    // 体重
    const ws = d.weights || [];
    $('weightMeta').textContent = ws.length + ' 条';
    $('weightTable').innerHTML = '<tr><th>日期</th><th class="num">体重</th><th class="num">BMI</th></tr>' +
      (ws.length ? ws.slice().reverse().map(x => `<tr><td>${x.date||''}</td><td class="num">${fmt1(x.kg)} kg</td><td class="num">${x.bmi!=null?fmt1(x.bmi):'—'}</td></tr>`).join('') : '<tr><td colspan="3" class="empty">暂无体重记录</td></tr>');
    // 运动
    const wks = d.workouts_all || [];
    $('allWorkoutsMeta').textContent = wks.length + ' 条';
    $('allWorkoutsTable').innerHTML = '<tr><th>日期</th><th>类型</th><th class="num">时长</th><th class="num">距离</th><th class="num">均心率</th><th class="num">消耗</th></tr>' +
      (wks.length ? wks.map(x => `<tr><td>${x.date||''}</td><td><span class="tag info">${x.sport||'—'}</span></td><td class="num">${x.minutes} 分</td><td class="num">${fmt1(x.distance_km)} km</td><td class="num">${x.avg_hr??'—'}</td><td class="num">${x.kcal??'—'}</td></tr>`).join('') : '<tr><td colspan="6" class="empty">暂无运动记录</td></tr>');
    // 睡眠
    const sl = d.sleeps || [];
    $('sleepMeta').textContent = sl.length + ' 天';
    $('sleepTable').innerHTML = '<tr><th>日期</th><th class="num">总时长</th><th class="num">深睡</th><th class="num">浅睡</th><th class="num">REM</th><th class="num">清醒</th></tr>' +
      (sl.length ? sl.map(x => `<tr><td>${x.date||''}</td><td class="num">${x.asleep_min?((x.asleep_min/60|0)+'h'+String(x.asleep_min%60).padStart(2,'0')):'—'}</td><td class="num">${x.deep_min??'—'}</td><td class="num">${x.light_min??'—'}</td><td class="num">${x.rem_min??'—'}</td><td class="num">${x.awake_min??'—'}</td></tr>`).join('') : '<tr><td colspan="6" class="empty">暂无睡眠数据</td></tr>');
  } catch(e) { if (String(e.message) !== '401') toast('加载失败：' + e.message, 'bad'); }
}

/* ---------- 同步 ---------- */
async function doSync(url, btn){
  const btns = [$('btnSync'), $('btnHeroSync'), $('btnSyncFull'), $('btnSyncHot')].filter(Boolean);
  btns.forEach(b => b.disabled = true);
  if (btn) btn.textContent = '同步中…';
  $('syncMsg').textContent = '同步中…';
  try {
    const r = await api(url);
    const s = r.summary || {};
    const n = Object.values(s.domains||{}).reduce((a,v)=>a+(v.fetched||0),0);
    const errs = Object.entries(s.domains||{}).filter(([,v])=>v.error).map(([k])=>k);
    toast(errs.length ? ('完成，' + errs.length + ' 个域失败：' + errs.join(',')) : ('同步完成：' + n + ' 条'), errs.length ? 'bad' : 'ok');
    $('syncMsg').textContent = '完成：' + n + ' 条';
    await loadAll();
    if (!$('view-data').hidden) await loadData();
  } catch(e) {
    if (String(e.message) !== '401') { $('syncMsg').textContent = '失败：' + e.message; toast('同步失败：' + e.message, 'bad'); }
  }
  btns.forEach(b => b.disabled = false);
  if (btn) btn.textContent = btn.dataset.label || btn.textContent;
}

/* ---------- AI 周报 ---------- */
$('btnInsight').onclick = async () => {
  const b = $('btnInsight'); b.disabled = true; $('insightMeta').textContent = '生成中…';
  try {
    const r = await api('/api/insight?days=7');
    $('insightText').textContent = r.text || '（空）';
    $('insightMeta').textContent = (r.mode === 'llm' ? 'AI 模型' : '规则版') + (r.cached ? ' · 缓存' : '');
  } catch(e) { if (String(e.message) !== '401') { $('insightText').textContent = '失败：' + e.message; } }
  b.disabled = false;
};

/* ---------- 扫码登录 ---------- */
let loginLinkUrl = '';
function escHtml(x){ return String(x).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function renderLoginFallback(url, label, note){
  if (!url) {
    if (loginLinkUrl) { $('loginLink').innerHTML = ''; loginLinkUrl = ''; }
    return;
  }
  if (loginLinkUrl === url) return;          // 同一张票不重建，避免输入框被刷新
  loginLinkUrl = url;
  $('loginLink').innerHTML =
    '<details class="login-fallback"><summary>' + label + '</summary>' +
    '<div class="hint" style="margin-top:6px">' + note + '</div>' +
    '<div class="row" style="margin-top:8px">' +
      '<input id="fallbackUrl" class="grow mono" readonly value="' + escHtml(url) + '" onclick="this.select()">' +
      '<button class="btn small" id="btnCopyFallback">复制链接</button>' +
      '<a class="btn small" id="btnOpenFallback" target="_blank" rel="noopener">打开</a>' +
    '</div></details>';
  $('btnOpenFallback').href = url;
  $('btnCopyFallback').onclick = async () => {
    try { await navigator.clipboard.writeText(url); toast('已复制登录链接'); }
    catch(e){ const i = $('fallbackUrl'); i.select(); try { document.execCommand('copy'); toast('已复制'); } catch(_){} }
  };
}
function renderQr(s){
  const box = $('qrWrap');
  const hm = t => t ? new Date(t*1000).toLocaleTimeString('zh-CN', {hour12:false}) : '';
  if (s.state === 'ok' || (s.logged_in && s.state === 'idle')) {
    $('loginDot').className = 'dot ok'; $('loginState').textContent = '已登录';
    box.innerHTML = '<div class="qr-placeholder" style="color:var(--teal);border-color:#234a3e">已登录 ✅</div>';
    $('btnQrCancel').hidden = true; $('loginMsg').innerHTML = '';
    loginQrUrl = ''; renderLoginFallback('', '', '');
    return;
  }
  if (s.state === 'waiting' || s.state === 'starting') {
    $('loginDot').className = 'dot run'; $('loginState').textContent = '等待扫码…';
    if (s.qr_image && s.qr_image !== loginQrUrl) {
      loginQrUrl = s.qr_image;
      box.innerHTML = `<div class="qr-frame"><img src="${U('/api/login/qr?t=' + encodeURIComponent(s.qr_image))}" alt="二维码"></div>`;
    }
    $('btnQrCancel').hidden = false;
    $('loginMsg').innerHTML = '<span style="color:var(--amber)">等待手机确认…</span>' + (s.qr_at ? ' <span style="color:var(--muted)">本码生成于 ' + hm(s.qr_at) + '</span>' : '');
    renderLoginFallback(s.login_url,
      '只有一台手机？用登录链接确认（手机浏览器需已登录小米账号）',
      '在手机上打开链接并确认登录（手机浏览器同样需已登录该小米账号）。注意：<b>PC/桌面浏览器、未登录小米账号或二维码已过期时</b>，小米会提示「非法请求 / 登录验证失败」，这是小米的限制，不是故障；最稳的是用<b>已登录小米账号的米家 App</b>扫码。链接与二维码是同一张票，换码后旧链接立即失效。');
    return;
  }
  if (s.state === 'confirm') {
    $('loginDot').className = 'dot run'; $('loginState').textContent = '需要安全验证';
    box.innerHTML = '<div class="qr-placeholder" style="color:var(--amber);border-color:#554321">小米要求安全验证<br>打开右侧链接完成</div>';
    $('btnQrCancel').hidden = true;
    $('loginMsg').innerHTML = '<span style="color:var(--amber)">' + escHtml(s.message || '小米要求安全验证') + '</span><br><span style="color:var(--muted)">完成后点「生成二维码」重新扫码。</span>';
    renderLoginFallback(s.confirm_url || s.login_url,
      '打开安全验证链接（在手机上完成）',
      '在手机上打开此链接完成验证，然后回来点「生成二维码」重新扫码。');
    return;
  }
  if (s.state === 'failed') {
    $('loginDot').className = 'dot bad'; $('loginState').textContent = '登录失败';
    $('loginMsg').innerHTML = '<span style="color:var(--danger)">' + escHtml(s.message || '请重试') + '</span>';
    $('btnQrCancel').hidden = true;
    renderLoginFallback('', '', '');
  }
}
async function refreshLogin(){
  try {
    const s = await api('/api/login/status');
    renderQr(s);
    if (s.state === 'waiting' || s.state === 'starting') {
      if (!loginTimer) loginTimer = setInterval(pollLogin, 2000);
    }
  } catch(e) {}
}
async function pollLogin(){
  try {
    const s = await api('/api/login/status');
    renderQr(s);
    if (s.state === 'ok') {
      clearInterval(loginTimer); loginTimer = null; loginQrUrl = '';
      toast('登录成功'); loadAll();
    } else if (s.state === 'failed' || s.state === 'idle' || s.state === 'confirm') {
      clearInterval(loginTimer); loginTimer = null;
    }
  } catch(e) {}
}
async function startQr(){
  $('btnQrStart').disabled = true; $('loginMsg').textContent = '正在生成二维码…';
  loginQrUrl = ''; loginLinkUrl = ''; $('loginLink').innerHTML = '';
  try {
    const s = await api('/api/login/start', {method:'POST'});
    renderQr(s);
    if (!loginTimer) loginTimer = setInterval(pollLogin, 2000);
  } catch(e) { if (String(e.message) !== '401') $('loginMsg').textContent = '失败：' + e.message; }
  $('btnQrStart').disabled = false;
}
async function cancelQr(){
  try { await api('/api/login/cancel', {method:'POST'}); } catch(e) {}
  clearInterval(loginTimer); loginTimer = null; loginQrUrl = ''; loginLinkUrl = '';
  $('btnQrCancel').hidden = true; $('loginMsg').innerHTML = ''; $('loginState').textContent = '未登录'; $('loginDot').className = 'dot';
  $('loginLink').innerHTML = '';
  $('qrWrap').innerHTML = '<div class="qr-placeholder">未登录。点右侧「生成二维码」。</div>';
}

/* ---------- MCP 配置 ---------- */
function renderMcp(d){
  const base = (d && d.mcp_base) || location.origin;
  const cfg = { mcpServers: { "mi-health": {
    command: "/path/to/venv-mcp/bin/python",
    args: ["/path/to/app/mcp_server.py"],
    env: { MI_SYNC_BASE: base, MI_SYNC_TOKEN: TOKEN || SERVER_TOKEN || "<令牌>" }
  }}};
  const el = $('mcpConfig'); if (el) el.textContent = JSON.stringify(cfg, null, 2);
}
$('btnCopyMcp').onclick = async () => {
  try { await navigator.clipboard.writeText($('mcpConfig').textContent); toast('已复制 MCP 配置'); } catch(e) { toast('复制失败', 'bad'); }
};

/* ---------- 令牌 ---------- */
async function refreshToken(){
  try {
    const r = await api('/api/token');
    if (r.configured) {
      $('tokenValue').value = r.token || '';
      $('tokenMeta').textContent = '已设置';
      $('tokenMsg').textContent = '';
    } else {
      $('tokenValue').value = '';
      $('tokenMeta').textContent = '未设置（局域网免令牌）';
    }
  } catch(e) {}
}
$('btnTokenShow').onclick = async () => {
  try {
    const r = await api('/api/token');
    $('tokenValue').value = r.token || '(未设置)';
    if (r.token) toast('已显示令牌（仅本页面可见）');
  } catch(e) { toast('读取失败：' + e.message, 'bad'); }
};
$('btnTokenCopy').onclick = async () => {
  try {
    let v = $('tokenValue').value;
    if (!v) { const r = await api('/api/token'); v = r.token || ''; $('tokenValue').value = v; }
    if (!v) return toast('还没有设置令牌', 'bad');
    await navigator.clipboard.writeText(v); toast('已复制令牌');
  } catch(e) { toast('复制失败', 'bad'); }
};
$('btnTokenGen').onclick = async () => {
  try {
    const r = await api('/api/token', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({})});
    setToken(r.token); $('tokenValue').value = r.token; $('tokenMeta').textContent = '已设置';
    $('tokenMsg').textContent = '已生成并保存到数据目录 .env，浏览器也已记住。';
    toast('已启用新令牌');
    await loadAll();
  } catch(e) { toast('设置失败：' + e.message, 'bad'); }
};
$('btnTokenClear').onclick = async () => {
  if (!confirm('清除访问令牌后，局域网内任何人都能打开面板和接口。确定？')) return;
  try {
    await api('/api/token', {method:'DELETE'});
    setToken(''); $('tokenValue').value = ''; $('tokenMeta').textContent = '未设置（局域网免令牌）';
    $('tokenMsg').textContent = '令牌已清除，重启后依然免令牌。';
    toast('已清除令牌'); await loadAll();
  } catch(e) { toast('清除失败：' + e.message, 'bad'); }
};
$('gateSave').onclick = async () => {
  const v = $('gateToken').value.trim(); if (!v) return;
  setToken(v);
  try {
    const r = await fetch(U('/api/status'), {headers: {'X-Auth-Token': v}});
    if (r.status === 401) { $('gateMsg').textContent = '令牌不对，请重试'; return; }
    showGate(false); await loadAll(); route();
  } catch(e) { $('gateMsg').textContent = '连接失败'; }
};

/* ---------- 事件 ---------- */
$('btnSync').onclick = () => doSync('/api/sync?days=30', $('btnSync'));
$('btnHeroSync').onclick = () => doSync('/api/sync?days=30', $('btnHeroSync'));
$('btnSyncFull').onclick = () => doSync('/api/sync?days=30', $('btnSyncFull'));
$('btnSyncHot').onclick = () => doSync('/api/sync?hot=1', $('btnSyncHot'));
$('btnLogin').onclick = () => { location.hash = '#login'; startQr(); };
$('btnHeroLogin').onclick = () => { location.hash = '#login'; startQr(); };
$('btnQrStart').onclick = startQr;
$('btnQrCancel').onclick = cancelQr;
$('btnDataRefresh').onclick = loadData;

/* ---------- 启动 ---------- */
(async () => {
  try {
    const h = await (await fetch(U('/api/ping'))).json();
    if (h.requires_token && !TOKEN && !h.gateway) { showGate(true); $('topConnection').textContent = '需要令牌'; $('topDot').className = 'dot bad'; return; }
  } catch(e) { $('topConnection').textContent = '连接失败'; $('topDot').className = 'dot bad'; }
  await loadAll();
  route();
  setInterval(() => { if (!document.hidden && !$('view-overview').hidden) loadAll(); }, 30000);
})();
</script>
</body>
</html>
"""


def render(base: str = "") -> str:
    """base: 反代/统一网关前缀（如 /app/mihealthmcp）；直连时为空。"""
    b = base.rstrip("/")
    return PAGE.replace("__BASE__", b).replace("__ICON__", b + "/icon.png")
