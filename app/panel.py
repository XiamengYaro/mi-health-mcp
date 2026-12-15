"""Web 面板：状态 / 扫码登录 / 同步 / 今日概览 / MCP 接入配置。

页面本身是静态壳，不含数据；所有数据走 /api/*（有令牌时由浏览器带 X-Auth-Token）。
"""
from __future__ import annotations

PAGE = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>小米健康 · MCP 控制台</title>
<style>
:root{--bg:#000;--card:#1a1a1a;--card2:#242424;--line:#2c2c2e;--ink:#f2f2f2;--muted:#8a8a8e;
--orange:#ff612e;--green:#36d16f;--red:#ff4d4f;--blue:#3aa0ff;--purple:#9c6bde}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:920px;margin:0 auto;padding:16px 14px 60px}
header{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:6px}
h1{font-size:22px;margin:0;font-weight:600}
.sub{font-size:12px;color:var(--muted);margin-top:4px}
.pill{font-size:11px;padding:4px 10px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.pill.ok{color:var(--green);border-color:#1f5f3a}
.pill.bad{color:var(--red);border-color:#5f1f1f}
.card{background:var(--card);border-radius:16px;padding:14px;margin-top:12px}
.card h2{font-size:14px;margin:0 0 10px;color:var(--muted);font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.mini{background:var(--card2);border-radius:12px;padding:10px 12px}
.mini .k{font-size:11px;color:var(--muted);margin-bottom:4px}
.mini .v{font-size:20px;font-weight:650}
.mini .u{font-size:11px;color:var(--muted);margin-left:2px;font-weight:400}
button{font:inherit;font-size:13px;padding:9px 14px;border-radius:12px;border:0;background:var(--card2);color:var(--ink);cursor:pointer}
button.primary{background:var(--orange);color:#fff;font-weight:600}
button:disabled{opacity:.5;cursor:default}
button:active{transform:scale(.98)}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
input{font:inherit;font-size:13px;padding:9px 11px;border-radius:10px;border:1px solid var(--line);background:#0f0f0f;color:var(--ink);flex:1;min-width:180px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:7px 6px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-size:11px;font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
code{background:#0f0f0f;border:1px solid var(--line);border-radius:6px;padding:2px 6px;font-size:12px;word-break:break-all}
pre{background:#0f0f0f;border:1px solid var(--line);border-radius:10px;padding:10px;font-size:12px;overflow:auto;margin:8px 0 0}
.hint{font-size:12px;color:var(--muted);line-height:1.7}
.qr{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
.qr img{width:220px;height:220px;background:#fff;border-radius:12px}
.qrbox{width:220px;height:220px;border-radius:12px;background:#0f0f0f;border:1px dashed var(--line);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px;text-align:center;padding:10px}
a{color:var(--blue);word-break:break-all}
.msg{font-size:13px;margin-top:8px}
.ok{color:var(--green)} .bad{color:var(--red)} .warn{color:#ffbb00}
.hide{display:none}
footer{margin-top:18px;font-size:12px;color:var(--muted)}
</style>
</head><body><div class="wrap">
<header>
  <div><h1>小米健康 · MCP 控制台</h1><div class="sub" id="sub">连接中…</div></div>
  <div class="row"><span class="pill" id="loginPill">—</span><span class="pill" id="tokPill">—</span></div>
</header>

<div class="card" id="tokCard" style="display:none">
  <h2>访问令牌</h2>
  <div class="row"><input id="tokInput" placeholder="输入 X-Auth-Token（服务端设置了令牌才需要）"><button class="primary" id="tokSave">保存</button></div>
  <div class="hint">令牌保存在本浏览器 localStorage，不会上传到别处。令牌来源：服务端环境变量 <code>MI_SYNC_TOKEN</code>，或数据目录下 <code>.env</code> 里的同名项（fnOS 为 <code>/vol6/@appdata/mihealthmcp/.env</code>）。也可以直接用带令牌的链接打开：<code>/?token=你的令牌</code>，打开一次后自动记住。</div>
</div>

<div class="card">
  <h2>扫码登录（小米运动健康）</h2>
  <div class="qr">
    <div id="qrWrap"><div class="qrbox" id="qrBox">未登录。点右侧按钮生成二维码。</div></div>
    <div style="flex:1;min-width:220px">
      <div class="row">
        <button class="primary" id="loginBtn">生成二维码</button>
        <button id="loginCancel" class="hide">取消</button>
      </div>
      <div class="msg" id="loginMsg"></div>
      <div class="hint" style="margin-top:8px">用手机上的 <b>小米运动健康</b> 扫一扫，或在手机浏览器打开登录链接确认。码约 2 分钟过期，过期会自动换新码。</div>
      <div id="loginLinkWrap" class="hint" style="margin-top:6px"></div>
    </div>
  </div>
</div>

<div class="card">
  <h2>今日概览</h2>
  <div class="grid" id="todayGrid"><div class="mini"><div class="k">加载中</div><div class="v">—</div></div></div>
  <div class="hint" id="todayHint" style="margin-top:8px"></div>
</div>

<div class="card">
  <h2>同步</h2>
  <div class="row">
    <button class="primary" id="syncAll">全量同步（约 10s）</button>
    <button id="syncHot">热域同步（约 4s）</button>
    <span class="hint" id="syncMsg"></span>
  </div>
  <div style="margin-top:10px;overflow:auto"><table id="domTable"></table></div>
</div>

<div class="card">
  <h2>接入 MCP（Hermes / 其他客户端）</h2>
  <div class="hint">把下面的配置加到 Hermes 或 MCP 客户端；本机可直接用下面的地址与令牌。</div>
  <pre id="mcpConfig">加载中…</pre>
  <div class="row" style="margin-top:8px"><button id="copyBtn">复制配置</button></div>
</div>

<footer>mi-health-mcp · 数据只在本机 NAS · <a href="/dashboard" target="_blank">看板</a></footer>
</div>

<script>
const $ = id => document.getElementById(id);
let TOKEN = new URLSearchParams(location.search).get('token') || localStorage.getItem('mi_token') || '';
const H = () => TOKEN ? {'X-Auth-Token': TOKEN} : {};
let loggedIn = false, pollTimer = null, qrRefresh = null;

function setToken(t){ TOKEN = t; if (t) localStorage.setItem('mi_token', t); else localStorage.removeItem('mi_token'); }
async function api(path, opt={}){
  const r = await fetch(path, {...opt, headers: {...H(), ...(opt.headers||{})}});
  if (r.status === 401) throw new Error('401 需要令牌');
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}
const fmt0 = n => n==null||isNaN(n) ? '—' : Math.round(n).toLocaleString();
const fmt1 = n => n==null||isNaN(n) ? '—' : (+n).toFixed(1);

async function loadStatus(){
  try {
    const h = await (await fetch('/api/ping')).json();
    if (h.requires_token && !TOKEN) { $('tokCard').style.display='block'; $('tokPill').textContent='需要令牌'; $('tokPill').className='pill warn'; return false; }
    $('tokPill').textContent = h.requires_token ? '令牌已设置' : '无令牌（局域网）';
    const s = await api('/api/status');
    loggedIn = !!s.logged_in;
    $('loginPill').textContent = loggedIn ? '已登录' : '未登录';
    $('loginPill').className = 'pill ' + (loggedIn ? 'ok' : 'bad');
    $('sub').textContent = '上次同步 ' + (s.last_sync_at ? new Date(s.last_sync_at*1000).toLocaleString('zh-CN') : '—');
    renderDomains(s.domains || {});
    renderMcp(s);
    return true;
  } catch(e) {
    $('sub').textContent = '连接失败：' + e.message;
    return false;
  }
}

function renderDomains(domains){
  const rows = Object.entries(domains).map(([k,v]) =>
    `<tr><td>${v.label||k}</td><td class="num">${v.count??0}</td><td class="num">${v.last? new Date(v.last*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}) : '—'}</td></tr>`).join('');
  $('domTable').innerHTML = '<tr><th>数据域</th><th class="num">条数</th><th class="num">最后同步</th></tr>' + rows;
}

function renderMcp(s){
  const base = location.origin;
  const cfg = {
    mcpServers: {
      "mi-health": {
        command: "/path/to/venv/bin/python",
        args: ["/path/to/mcp_server.py"],
        env: { MI_SYNC_BASE: base, MI_SYNC_TOKEN: TOKEN || "<令牌>" }
      }
    }
  };
  $('mcpConfig').textContent = JSON.stringify(cfg, null, 2);
}

async function loadToday(){
  try {
    const t = await api('/api/today');
    const st = t.steps||{}, c = t.consumption||{}, act = t.activity||{}, sl = (t.sleep||[])[0]||{};
    const intake = (t.intake||{}).kcal || 0;
    const tdee = (c.resting_kcal||0) + (c.active_kcal||0);
    const deficit = (intake>0 && tdee>0) ? Math.round(tdee - intake) : null;
    $('todayGrid').innerHTML = [
      ['步数', fmt0(st.steps), '步'],
      ['活动', fmt0(act.active_kcal ?? c.active_kcal), 'kcal'],
      ['摄入', intake ? fmt0(intake) : '—', 'kcal'],
      ['缺口', deficit==null ? '—' : fmt0(deficit), 'kcal'],
      ['睡眠', sl.asleep_min ? (sl.asleep_min/60|0)+'h'+String(sl.asleep_min%60).padStart(2,'0') : '—', ''],
      ['体重', t.weight ? fmt1(t.weight.weight_kg) : '—', 'kg'],
    ].map(([k,v,u]) => `<div class="mini"><div class="k">${k}</div><div class="v">${v}<span class="u">${u}</span></div></div>`).join('');
    $('todayHint').textContent = intake>0 ? '' : '还没有记食物：缺口算不出来（不会编数字）。';
  } catch(e) { /* ignore */ }
}

async function startLogin(){
  $('loginBtn').disabled = true; $('loginMsg').textContent = '正在生成二维码…';
  try {
    const s = await api('/api/login/start', {method:'POST'});
    renderLogin(s);
    if (!pollTimer) pollTimer = setInterval(pollLogin, 2000);
  } catch(e){ $('loginMsg').textContent = '失败：' + e.message; }
  $('loginBtn').disabled = false;
}

async function cancelLogin(){
  try { await api('/api/login/cancel', {method:'POST'}); } catch(e){}
  clearInterval(pollTimer); pollTimer = null;
  $('loginMsg').textContent = '';
  $('loginBtn').disabled = false; $('loginCancel').classList.add('hide');
}

async function pollLogin(){
  try {
    const s = await api('/api/login/status');
    renderLogin(s);
    if (s.state === 'ok') {
      clearInterval(pollTimer); pollTimer = null;
      $('loginBtn').disabled = false; $('loginCancel').classList.add('hide');
      loadStatus(); loadToday();
    }
    if (s.state === 'failed' || s.state === 'idle') {
      $('loginBtn').disabled = false;
    }
  } catch(e){ /* keep polling */ }
}

function renderLogin(s){
  const box = $('qrBox');
  if (s.state === 'ok') {
    $('loginPill').textContent = '已登录'; $('loginPill').className = 'pill ok';
    $('loginMsg').innerHTML = '<span class="ok">登录成功 ✅</span>';
    $('qrWrap').innerHTML = '<div class="qrbox" style="color:#36d16f">已登录</div>';
    $('loginCancel').classList.add('hide');
    return;
  }
  if (s.qr_image) {
    if (qrRefresh !== s.qr_image) {
      qrRefresh = s.qr_image;
      $('qrWrap').innerHTML = `<img src="/api/login/qr?t=${encodeURIComponent(s.qr_image)}" alt="QR">`;
      $('loginMsg').innerHTML = '<span class="warn">等待扫码确认…</span>';
    }
    $('loginCancel').classList.remove('hide');
  } else if (s.state === 'failed') {
    $('loginMsg').innerHTML = '<span class="bad">' + (s.message||'登录失败') + '</span>';
  } else if (s.state === 'waiting') {
    $('loginMsg').textContent = '正在等待二维码…';
  }
  $('loginLinkWrap').innerHTML = s.login_url
    ? '打不开二维码？打开登录链接：<a href="' + s.login_url + '" target="_blank">' + s.login_url.slice(0,70) + '…</a>' : '';
}

$('tokSave').onclick = () => { setToken($('tokInput').value.trim()); location.reload(); };
$('loginBtn').onclick = startLogin;
$('loginCancel').onclick = cancelLogin;
$('syncAll').onclick = () => doSync('/api/sync?days=30');
$('syncHot').onclick = () => doSync('/api/sync?hot=1');
async function doSync(url){
  $('syncMsg').textContent = '同步中…'; $('syncAll').disabled = $('syncHot').disabled = true;
  try {
    const r = await api(url);
    const s = r.summary || {};
    const n = Object.values(s.domains||{}).reduce((a,v)=>a+(v.fetched||0),0);
    $('syncMsg').innerHTML = `<span class="ok">完成：${n} 条</span>`;
    await loadStatus(); await loadToday();
  } catch(e){ $('syncMsg').innerHTML = '<span class="bad">失败：' + e.message + '</span>'; }
  $('syncAll').disabled = $('syncHot').disabled = false;
}
$('copyBtn').onclick = async () => { try { await navigator.clipboard.writeText($('mcpConfig').textContent); $('copyBtn').textContent='已复制'; setTimeout(()=>$('copyBtn').textContent='复制配置',1500);} catch(e){} };

(async () => {
  const ok = await loadStatus();
  if (!ok) return;
  await loadToday();
  // 进入页面时如果正在等待扫码，恢复轮询
  try {
    const s = await api('/api/login/status');
    if (s.state === 'waiting' || s.state === 'starting') { renderLogin(s); pollTimer = setInterval(pollLogin, 2000); }
  } catch(e){}
})();
</script>
</body></html>
"""


def render() -> str:
    return PAGE
