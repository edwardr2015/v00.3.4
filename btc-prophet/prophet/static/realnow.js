'use strict';
// 2.6.11: one bar on every page that says what REAL money is doing this round, with a Stop button.
(function(){
  if(window.self!==window.top){                       // 2.6.12: shown inside a tab of the one-page app
    const fix=()=>document.querySelectorAll('a[href^="/"]').forEach(a=>{a.target='_top';});
    fix();new MutationObserver(fix).observe(document.body,{childList:true,subtree:true});
    return;
  }
  const css=`#realnow{position:sticky;top:0;z-index:60;display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;
    padding:10px 16px;background:#11161f;border-bottom:1px solid #2a3445;font:14px/1.3 -apple-system,system-ui,sans-serif;color:#dfe6f1}
    #realnow b{font-size:15px;letter-spacing:.02em}#realnow .rn-status{padding:3px 10px;border-radius:999px;font-weight:700;background:#273042}
    #realnow .rn-status.play{background:#173b2a;color:#7fe0aa}#realnow .rn-status.skip{background:#3b3017;color:#f0cf7a}
    #realnow .rn-status.off{background:#2a2f39;color:#9aa6b8}#realnow .rn-status.bad{background:#3d1b20;color:#ff9aa6}
    #realnow small{color:#9aa6b8}#realnow .rn-money{margin-left:auto}#realnow button{border:1px solid #c4505d;background:#2b1418;
    color:#ffb3bc;border-radius:8px;padding:7px 12px;font-weight:700;cursor:pointer}#realnow button[hidden]{display:none}`;
  const style=document.createElement('style');style.textContent=css;document.head.append(style);
  const bar=document.createElement('div');bar.id='realnow';
  bar.innerHTML='<b>REAL MONEY</b><span class="rn-status off" id="rn-status">…</span><span id="rn-detail"></span>'+
    '<span class="rn-money" id="rn-money"></span><small id="rn-brakes"></small><button type="button" id="rn-stop" hidden>■ Stop real money</button>';
  document.body.prepend(bar);
  const $=id=>document.getElementById(id);
  const money=n=>n==null?'—':(n<0?'-$':'$')+Math.abs(n).toFixed(2);
  const tone={PLAYING:'play',PLAYED:'play','SENDING ORDER':'play',SKIPPING:'skip','TRIED, NOT FILLED':'skip',WAITING:'skip',
              OFF:'off','PREVIEW ONLY (no money)':'off','ORDER ERROR':'bad'};
  async function load(){
    try{
      const r=await fetch('/api/live/now',{credentials:'same-origin'});if(!r.ok)return;const s=await r.json();
      const st=$('rn-status');st.textContent=s.mode==='LIVE'?s.status:s.mode==='PREVIEW'?'PREVIEW (no money)':'OFF';
      st.className='rn-status '+(tone[s.status]||'off');
      $('rn-detail').textContent=s.detail+(s.cooling_minutes?` · paused ${s.cooling_minutes} min after a losing streak`:'');
      $('rn-money').textContent=`Today ${money(s.today_pnl)} (${s.today_trades} trades) · Since go-live ${money(s.pnl)}, ${s.wins}W ${s.losses}L`+
        (s.account!=null?` · Polymarket ${money(s.account)}`:'');
      const b=s.breakdown;
      $('rn-brakes').textContent=b?`Polymarket ${money(b.now)} = start ${money(b.start)} · bot ${money(b.bot)}`+
        (b.bot_open?` · in open trade -${money(b.bot_open)}`:'')+` · deposits/bonuses ${money(b.deposits_bonuses)} · your other trades/open ${money(b.other)}`:s.brakes;
      $('rn-brakes').title=s.brakes;
      $('rn-stop').hidden=s.mode==='OFF';
    }catch(e){}
  }
  $('rn-stop').onclick=async()=>{
    if(!confirm('Stop real-money trading now? Paper trading keeps running. Turning it back on is done on the Mac.'))return;
    const r=await fetch('/api/live/mode/off',{method:'POST',credentials:'same-origin',headers:{'X-Prophet-Control':'local-dashboard'}});
    const d=await r.json().catch(()=>({}));
    alert(r.ok?'Real money is OFF.':'Could not stop: '+(d.detail||r.status));load();
  };
  load();setInterval(load,3000);
})();
