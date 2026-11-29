'use strict';
// 2.6.12: one page. Real money first; the older pages live inside tabs.
const $=id=>document.getElementById(id);
const money=n=>n==null?'—':(n<0?'-$':'$')+Math.abs(n).toFixed(2);
const FRAMES={round:'/classic/live',paths:'/classic/command',paper:'/classic',settings:'/classic/remote'};
function tone(el,n){el.classList.remove('up','down');if(n>0)el.classList.add('up');if(n<0)el.classList.add('down');}
function show(tab){
  if(!['real','round','paths','paper','settings'].includes(tab))tab='real';
  document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab));
  document.querySelectorAll('.pane').forEach(p=>p.classList.toggle('on',p.id==='p-'+tab));
  const pane=$('p-'+tab);
  if(FRAMES[tab]&&!pane.querySelector('iframe')){const f=document.createElement('iframe');f.src=FRAMES[tab];f.title=tab;pane.append(f);}
  history.replaceState(null,'','/?tab='+tab);
  try{localStorage.setItem('prophet-tab',tab);}catch(e){}
}
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>show(b.dataset.tab));
const want=new URLSearchParams(location.search).get('tab');
let saved=null;try{saved=localStorage.getItem('prophet-tab');}catch(e){}
show(want||saved||'real');

async function get(u){const r=await fetch(u,{credentials:'same-origin'});if(r.status===401){location.href='/login?next=/';throw Error('login');}return r.json();}
const TONE={PLAYING:'play',PLAYED:'play','SENDING ORDER':'play',SKIPPING:'skip','TRIED, NOT FILLED':'skip',WAITING:'skip',OFF:'off','PREVIEW ONLY (no money)':'off','ORDER ERROR':'bad'};
async function real(){
  let s,l;
  try{[s,l]=await Promise.all([get('/api/live/now'),get('/api/live')]);}catch(e){return;}
  const st=$('r-status');st.textContent=s.mode==='LIVE'?s.status:s.mode==='PREVIEW'?'PREVIEW':'OFF';st.className='rm-badge '+(TONE[s.status]||'off');
  $('r-detail').textContent=s.detail+(s.cooling_minutes?` · paused ${s.cooling_minutes} min after 3 losses`:'');
  $('r-follow').textContent=s.path?` Following: ${s.path.replace(/_/g,' ')} (${s.follows})`:` Following: ${s.follows} · no proven path right now`;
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
  $('r-trades').replaceChildren(...(filled.length?filled:[]).map(r=>{
    const tr=document.createElement('tr');
    const res=r.pnl==null?'Open':r.pnl>0?'Won':'Lost';
    const cells=[new Date(r.time*1000).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}),r.side,res,
      r.avg_price!=null?Math.round(r.avg_price*100)+'¢':'—',r.pnl==null?'—':money(r.pnl)];
    cells.forEach((c,i)=>{const td=document.createElement('td');td.textContent=c;if(i===4){td.className='n';tone(td,r.pnl);}if(i===2&&r.pnl!=null)tone(td,r.pnl);tr.append(td);});
    return tr;}));
  if(!filled.length){const tr=document.createElement('tr');const td=document.createElement('td');td.colSpan=5;td.className='muted';td.textContent='No filled real trades in the latest 20 orders.';tr.append(td);$('r-trades').append(tr);}
  $('r-missed').textContent=`Latest 20 real orders: ${filled.length} filled · ${missed} not filled · ${skipped} skipped (paper accounts are in the Paper research tab).`;
}
$('r-stop').onclick=async()=>{
  if(!confirm('Stop real-money trading now? Paper trading keeps running. Turning it back on is done on the Mac.'))return;
  const r=await fetch('/api/live/mode/off',{method:'POST',credentials:'same-origin',headers:{'X-Prophet-Control':'local-dashboard'}});
  const d=await r.json().catch(()=>({}));alert(r.ok?'Real money is OFF.':'Could not stop: '+(d.detail||r.status));real();
};
real();setInterval(real,5000);
