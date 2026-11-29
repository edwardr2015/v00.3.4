"""Build static/home.html: ONE scrolling page with all the data (no tabs, no frames)."""
import re
S = '/home/user/work/app/prophet/static/'
ls = open(S + 'livescreen.html').read()
cc = open(S + 'command.html').read()
style = lambda h: re.search(r'<style>(.*?)</style>', h, re.S).group(1)
ls_css, cc_css = style(ls), style(cc)
ls_css = ls_css.replace('body.ls{', 'body.ls-unused{')          # page background comes from the cc body
lsb = ls.split('<body class="ls">', 1)[1]
ccb = cc.split('<body class="cc">', 1)[1]
grab = lambda src, start, end: src[src.index(start):src.index(end, src.index(start)) + len(end)]
ls_top = grab(lsb, '<div class="ls-top">', '</div>\n<div class="ls-main">')[:-len('\n<div class="ls-main">')]
ls_main = grab(lsb, '<div class="ls-main">', '<div class="ls-bottom">')[:-len('<div class="ls-bottom">')]
ls_bottom = grab(lsb, '<div class="ls-bottom">', '<div class="ls-read">')[:-len('<div class="ls-read">')]
# accounts list and sound buttons move out of the chart row (paper goes to the bottom, sound to controls)
ls_main = re.sub(r'\s*<h3 style="margin-top:14px">Accounts</h3><div id="ls-accounts"></div>', '', ls_main)
ls_main = re.sub(r'\s*<h3 style="margin-top:14px" class="ls-hide">Sound</h3>.*?</button></div>', '</div>', ls_main, flags=re.S)
lock = grab(ccb, '<div class="cc-card" id="cc-lock"', 'resume paper</button></div>')
stats = grab(ccb, '<div class="cc-stats">', '</div>\n\n')
rest = ccb[ccb.index('<div class="cc-card"><h2>Logic paths'):ccb.rindex('</div>\n</body>')]
html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#070b12"><title>BTC Prophet</title><link rel="stylesheet" href="/static/style.css">
<style>{cc_css}
{ls_css}
/* 2.6.15 one page: two sections, never wider than the screen */
.hm{{grid-template-columns:minmax(0,1fr)}}.hm>*{{min-width:0}}
.hm-sub{{margin:6px 0 0;font-size:11px;letter-spacing:2px;color:var(--muted);text-transform:uppercase}}
.hm-h{{margin:18px 0 0;font-size:13px;letter-spacing:3px;color:var(--gold);text-transform:uppercase}}
.hm .ls-main,.hm .ls-bottom,.hm .ls-read{{padding:0}}
.hm-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}}
.hm-card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;min-width:0}}
.hm-card span{{display:block;font-size:10px;letter-spacing:1.5px;color:var(--muted);text-transform:uppercase}}
.hm-card strong{{display:block;font-size:26px;font-variant-numeric:tabular-nums;margin-top:2px}}
.hm-card small{{display:block;color:var(--muted);font-size:12px;margin-top:2px}}
.hm-round{{display:flex;align-items:center;gap:14px;flex-wrap:wrap}}
.hm-badge{{font-size:22px;font-weight:900;letter-spacing:1px;border-radius:12px;padding:8px 16px;background:#273042}}
.hm-badge.play{{background:#173b2a;color:#7fe0aa}}.hm-badge.skip{{background:#3b3017;color:#f0cf7a}}.hm-badge.off{{background:#2a2f39;color:#9aa6b8}}.hm-badge.bad{{background:#3d1b20;color:#ff9aa6}}
.hm-stop{{border:1px solid #c4505d;background:#2b1418;color:#ffb3bc;border-radius:10px;padding:10px 14px;font-weight:700;cursor:pointer}}
.hm-controls{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
.hm-nav{{display:flex;gap:6px;flex-wrap:wrap}}.hm-nav a{{font-size:13px;color:var(--muted);text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:4px 10px}}
details.hm-paper>summary{{cursor:pointer;font-size:13px;letter-spacing:3px;color:var(--gold);text-transform:uppercase;padding:6px 0}}
@media(max-width:640px){{.hm-card strong{{font-size:22px}}.hm .ls-bottom,.hm .ls-main{{grid-template-columns:minmax(0,1fr)}}.hm .ls-card{{min-width:0}}.hm .ls-decision{{font-size:34px}}}}
</style>
<script defer src="/static/winsound.js?v=2.6.0"></script><script defer src="/static/livescreen.js?v=2.6.17"></script>
<script defer src="/static/command.js?v=2.6.17"></script><script defer src="/static/home.js?v=2.6.17"></script></head>
<body class="cc">
<div class="cc-top"><div class="cc-brand">₿ BTC <b>PROPHET</b><small id="cc-version">—</small></div>
  <nav class="hm-nav"><a href="#real">Trading</a><a href="#research">Research</a></nav></div>
<div class="cc-wrap hm">
  {lock}

  <h2 class="hm-h" id="real">Trading</h2>
  <div class="hm-card hm-round"><div><span>This round · real money</span><div class="hm-badge off" id="r-status">…</div></div>
    <div style="flex:1;min-width:200px"><b id="r-detail">—</b><small id="r-follow"></small></div>
    <button class="hm-stop" id="r-stop" hidden>■ Stop real money</button></div>
  <div class="hm-grid">
    <div class="hm-card"><span>Polymarket cash</span><strong id="r-account">—</strong><small>Read from Polymarket</small></div>
    <div class="hm-card"><span>Real profit today</span><strong id="r-today">—</strong><small id="r-today-n">—</small></div>
    <div class="hm-card"><span>Real profit since go-live</span><strong id="r-pnl">—</strong><small id="r-wl">—</small></div>
    <div class="hm-card"><span>Bot money (cap $50)</span><strong id="r-cash">—</strong><small id="r-brakes">—</small></div>
  </div>
  <div class="hm-card"><span>Where the Polymarket balance comes from</span><div id="r-break" style="margin-top:6px">—</div></div>
  <div class="cc-card"><h2>Real trades</h2><div class="cc-scroll"><table class="cc-table"><thead><tr><th>Time</th><th>Side</th><th>Result</th><th class="num">Price</th><th class="num">Profit</th></tr></thead><tbody id="r-trades"></tbody></table></div>
    <p class="sub" id="r-missed" style="margin-top:8px"></p></div>

  <div class="cc-card"><h2>Real money switch</h2>
    <div class="hm-controls"><span class="hm-badge off" id="c-live-mode">…</span>
      <button class="button" id="c-off">Real money OFF</button>
      <button class="button" id="c-preview">PREVIEW (checks orders, sends none)</button>
      <button class="button primary" id="c-live">Go LIVE (real money)</button></div>
    <p class="sub" id="c-live-msg" style="margin-top:8px">Going LIVE only works on the Mac running the bot (not from the phone). Turning it OFF works anywhere.</p></div>
  <h3 class="hm-sub" id="round">This round</h3>
  {ls_main}
  {ls_bottom}

  <h2 class="hm-h" id="research">Research</h2>
  <h3 class="hm-sub" id="paths">Paths · who is in charge</h3>
  {rest.replace('<div class="cc-grid">', '<div class="cc-grid" id="caution">', 1)}

  <div class="cc-card" id="stoptest"><h2>Exit and skip tests (paper, same entries as real money, $1 each)</h2>
    <p class="sub" id="st-verdict">—</p>
    <div class="hm-grid">
      <div class="hm-card"><span>Hold to the end</span><strong id="st-hold">—</strong><small id="st-hold-n">—</small></div>
      <div class="hm-card"><span>Sell below 30¢ (calm/normal only)</span><strong id="st-stop">—</strong><small id="st-stop-n">—</small></div>
    </div>
    <p class="sub" id="st-since" style="margin-top:8px"></p></div>
  <h3 class="hm-sub" id="controls">Bot and updates</h3>
  <div class="cc-card"><div class="hm-controls">
    <button class="button" id="c-pause">Pause paper</button><button class="button" id="c-resume">Resume paper</button>
    <button class="button" id="c-check">Check for update</button><button class="button" id="c-install">Install update</button>
    <button class="button" id="ls-sound">🔊 Enable win sound</button><button class="button" id="ls-test">Test sound</button>
    <a class="button" href="/api/export/quick.xlsx">Quick report</a><a class="button" href="/reports/excel">All reports</a></div>
    <p class="sub" id="c-msg" style="margin-top:8px">—</p></div>

  <details class="hm-paper" id="paper"><summary>Paper research (not real money)</summary>
    <div class="cc-card"><h2>Paper accounts</h2><div id="ls-accounts"></div></div>
    {stats}
    <div style="display:none">{ls_top}<div id="ls-read"></div></div>
    <p class="sub"><a href="/classic" style="color:var(--gold)">Open the full research dashboard</a></p>
  </details>
</div>
<div class="ls-win" id="ls-win" hidden>WIN!</div>
</body></html>
'''
open(S + 'home.html', 'w').write(html)
print(len(html), "bytes")
