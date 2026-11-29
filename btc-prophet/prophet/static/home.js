'use strict';
// 2.6.12b: the one page. livescreen.js fills "This round", command.js fills paths, caution and flags;
// this file fills "Real money" and runs the controls.
(function(){
const $=id=>document.getElementById(id);
const money=n=>n==null?'—':(n<0?'-$':'$')+Math.abs(n).toFixed(2);
function tone(el,n){el.classList.remove('up','down');if(n>0)el.classList.add('up');if(n<0)el.classList.add('down');}
async function api(path,method='GET'){
  const r=await fetch(path,{method,credentials:'same-origin',headers:{'X-Prophet-Control':'local-dashboard'}});
  if(r.status===401){location.href='/login?next=/';throw Error('Sign in required');}
  const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.detail||('Error '+r.status));return d;}
const TONE={PLAYING:'play',PLAYED:'play','SENDING ORDER':'play',SKIPPING:'skip','TRIED, NOT FILLED':'skip',WAITING:'skip',OFF:'off','PREVIEW ONLY (no money)':'off','ORDER ERROR':'bad'};
async function real(){
  let s,l;
  try{[s,l]=await Promise.all([api('/api/live/now'),api('/api/live')]);}catch(e){return;}
  const st=$('r-status');st.textContent=s.mode==='LIVE'?s.status:s.mode==='PREVIEW'?'PREVIEW':'OFF';st.className='hm-badge '+(TONE[s.status]||'off');
  $('r-detail').textContent=s.detail+(s.cooling_minutes?` · paused ${s.cooling_minutes} min after a losing streak`:'');
  $('r-follow').textContent=s.path?`Following: ${s.path.replace(/_/g,' ')} (${s.follows})`:`Following: ${s.follows} · no proven path right now`;
  $('r-stop').hidden=s.mode==='OFF';
  $('r-account').textContent=money(s.account);
  $('r-today').textContent=money(s.today_pnl);tone($('r-today'),s.today_pnl);$('r-today-n').textContent=`${s.today_trades} real trades today`;
  $('r-pnl').textContent=money(s.pnl);tone($('r-pnl'),s.pnl);$('r-wl').textContent=`${s.trades} settled · ${s.wins} won · ${s.losses} lost`;
  $('r-cash').textContent=money(s.cash);$('r-brakes').textContent=s.brakes;
  const b=s.breakdown;
  $('r-break').textContent=b?`Started ${money(b.start)} → now ${money(b.now)} = bot trades ${money(b.bot)}`+
    (b.bot_open?` · in an open bot trade ${money(-b.bot_open)}`:'')+` · deposits and bonuses ${money(b.deposits_bonuses)} · your own trades and other ${money(b.other)}`:
    'Shown once real trading has read the Polymarket balance.';
  const rows=(l.recent||[]).filter(r=>r.mode==='LIVE');
  const filled=rows.filter(r=>(r.filled||0)>0);
  const missed=rows.filter(r=>r.state==='NOT_FILLED').length, skipped=rows.filter(r=>String(r.state).startsWith('SKIPPED')).length;
  const body=$('r-trades');body.replaceChildren();
  for(const r of filled){
    const tr=document.createElement('tr');
    const cells=[new Date(r.time*1000).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}),r.side,
      r.pnl==null?'Open':r.pnl>0?'Won':'Lost',r.avg_price!=null?Math.round(r.avg_price*100)+'¢':'—',r.pnl==null?'—':money(r.pnl)];
    cells.forEach((c,i)=>{const td=document.createElement('td');td.textContent=c;if(i>=3)td.className='num';if(i===4||i===2)tone(td,r.pnl);tr.append(td);});
    body.append(tr);
  }
  if(!filled.length){const tr=document.createElement('tr');const td=document.createElement('td');td.colSpan=5;td.textContent='No filled real trades in the latest 20 orders.';tr.append(td);body.append(tr);}
  const f=s.fills||{};
  $('r-missed').textContent=`Latest 20 real orders: ${filled.length} filled · ${missed} not filled · ${skipped} skipped.`+
    (f.tried?` Fill rate since fresh quotes: ${f.filled}/${f.tried} (${Math.round(100*f.rate)}%), quote in ${f.quote_seconds}s.`:'');
}
$('r-stop').onclick=async()=>{
  if(!confirm('Stop real-money trading now? Paper trading keeps running. Turning it back on is done on the Mac.'))return;
  try{await api('/api/live/mode/off','POST');alert('Real money is OFF.');}catch(e){alert('Could not stop: '+e.message);}real();
};
const say=t=>{$('c-msg').textContent=t;};
async function act(path,done){try{const d=await api(path,'POST');say(done||d.message||'Done.');}catch(e){say(e.message);}}
$('c-pause').onclick=async()=>{await act('/api/control/pause','Paper paused. Open positions settle as normal.');setTimeout(status,800);};
$('c-resume').onclick=async()=>{await act('/api/control/resume','Paper resumed.');setTimeout(status,800);};
$('c-check').onclick=async()=>{say('Checking GitHub…');try{const u=await api('/api/remote/check','POST');say(u.message||'Checked.');}catch(e){say(e.message);}};
$('c-install').onclick=()=>{if(confirm('Back up the database, install the update and restart?'))act('/api/remote/install','Installing. The page comes back after the restart.');};
async function status(){
  // 2.6.14b: built from live facts, not the last update message (which could say "Press Resume" long after)
  try{
    const [u,st,now]=await Promise.all([api('/api/remote/status'),api('/api/state'),api('/api/live/now')]);
    const paper=st.emergency?'safety lock on':st.mode==='SIMULATE'?'running':st.mode==='OFF'?'paused':st.mode;
    const realWords={OFF:'OFF',PREVIEW:'PREVIEW (no money)',LIVE:'LIVE'};
    say(`Running ${u.release} (build ${u.build}) · Paper trading ${paper} · Real money ${realWords[now.mode]||now.mode}`+
        (u.pending?` · Update ${u.pending.build} ready to install`:''));
    const b=$('c-live-mode');b.textContent=realWords[now.mode]||now.mode;
    b.className='hm-badge '+(now.mode==='LIVE'?'play':now.mode==='PREVIEW'?'skip':'off');
    $('c-live').disabled=now.mode==='LIVE';$('c-off').disabled=now.mode==='OFF';$('c-preview').disabled=now.mode==='PREVIEW';
  }catch(e){}
}
const onMac=['127.0.0.1','localhost','[::1]','::1'].includes(location.hostname);
if(!onMac){$('c-live').title='Only works on the Mac running the bot';}
async function setLive(mode,extra){
  const headers={'X-Prophet-Control':'local-dashboard',...(extra||{})};
  const r=await fetch('/api/live/mode/'+mode,{method:'POST',credentials:'same-origin',headers});
  const d=await r.json().catch(()=>({}));
  $('c-live-msg').textContent=r.ok?`Real money is now ${d.mode}.`:(d.detail||('Error '+r.status));
  status();real();
}
$('c-off').onclick=()=>setLive('off');
$('c-preview').onclick=()=>setLive('preview');
$('c-live').onclick=()=>{
  if(!onMac){$('c-live-msg').textContent='Going LIVE only works on the Mac running the bot. Open http://127.0.0.1:8000 there.';return;}
  if(!confirm('Turn on REAL-MONEY trading?\n\n$1 per trade, at most $50 of your account, stops at -$10 a day. It follows: '+($('r-follow').textContent||'AUTO')+'\n\nPress OK only if you mean it.'))return;
  setLive('live',{'X-Prophet-Confirm':'real-money'});
};
status();setInterval(status,10000);
real();setInterval(real,5000);
async function stopTest(){
  try{
    const c=await api('/api/command');const t=c.stop_test;if(!t)return;
    $('st-verdict').textContent=t.verdict+(t.skip_wild_active?' · Real money now skips wild markets.':' · Real money enters every market its path signals.');
    const rows=Object.values(t.all||{}).map(o=>`${o.name}: ${money(o.net)} (${o.trades} trades, ${o.vs_hold>=0?'+':''}${o.vs_hold.toFixed(2)} vs hold)`);
    $('st-since').textContent=rows.join(' · ');
    $('st-hold').textContent=money(t.hold.net);tone($('st-hold'),t.hold.net);
    $('st-hold-n').textContent=`${t.hold.trades} trades · ${t.hold.wins} won · ${t.hold.full_losses} full losses`;
    $('st-stop').textContent=money(t.stop.net);tone($('st-stop'),t.stop.net);
    $('st-stop-n').textContent=`${t.stop.trades} trades · stop fired ${t.stop.stops}× (saved ${t.stop.saved}, sold ${t.stop.cut_winners} winners) · ${t.stop.full_losses} full losses`;
    if(c.fresh_since)$('st-since').textContent+=` · Paths and AUTO count only trades since ${new Date(c.fresh_since*1000).toLocaleString()} (live prices).`;
  }catch(e){}
}
stopTest();setInterval(stopTest,30000);
})();
