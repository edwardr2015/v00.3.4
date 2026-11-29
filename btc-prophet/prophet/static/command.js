'use strict';
(function(){ // 2.6.13: own scope, so this page and the one-page app can load several scripts
const $=id=>document.getElementById(id);
const money=n=>n==null?'—':(n<0?'-$':'$')+Math.abs(n).toFixed(2);
const pct=n=>n==null?'—':Math.round(n*100)+'%';
const cents=n=>n==null?'—':(n>=0?'+':'')+(n*100).toFixed(1)+'¢';
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
function tag(t,cls){return el('span','tag '+(cls||t),t);}
function tone(e,n){e.classList.remove('up','down');if(n>0)e.classList.add('up');if(n<0)e.classList.add('down');}
function row(cells){const tr=el('tr');for(const c of cells){const td=el('td',c.cls||'');if(c.node)td.append(c.node);else td.textContent=c.text==null?'—':c.text;if(c.small)td.append(el('small','',c.small));if(c.tone!=null)tone(td,c.tone);tr.append(td);}return tr;}
async function api(path,method='GET'){
  const r=await fetch(path,{method,headers:{'X-Prophet-Control':'local-dashboard'},credentials:'same-origin'});
  if(r.status===401){location.href='/login?next=/command';throw Error('Sign in required');}
  const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.detail||('Error '+r.status));return d;}
async function load(){
  let s;try{s=await api('/api/command');}catch(e){$('cc-version').textContent='Not reachable: '+e.message;return;}
  $('cc-version').textContent=`${s.version} · paper ${s.paper_mode==='SIMULATE'?'running':s.paper_mode} · updated ${new Date().toLocaleTimeString()}`;
  $('cc-lock').hidden=!s.locked;
  const l=s.ledger;
  $('s-live').textContent={OFF:'OFF',PREVIEW:'PREVIEW',LIVE:'LIVE'}[s.live_mode]||s.live_mode;
  $('s-live').className=s.live_mode==='LIVE'?'up':'';
  $('s-live-note').textContent=s.live_mode==='LIVE'?'Trading real money':s.live_mode==='PREVIEW'?'Checks orders, sends none':'No real orders';
  $('s-follow').textContent=s.following;
  $('s-cash').textContent=money(l.cash);
  $('s-cash-note').textContent=l.exchange_balance!=null?`Polymarket account ${money(l.exchange_balance)} · started with ${money(l.bankroll)}`:`Bankroll ${money(l.bankroll)} (real balance read at go-live)`;
  $('s-pnl').textContent=money(l.pnl);tone($('s-pnl'),l.pnl);
  $('s-wl').textContent=`${l.trades} trades · ${l.wins}W ${l.losses}L`;
  $('s-streak').textContent=l.win_streak||0;
  const b=s.sim;$('s-sim').textContent=money(b.cash);
  $('s-sim-note').textContent=`${b.trades} trades · ${b.wins}W ${b.losses}L · ${money(b.pnl)} · streak ${b.win_streak}${b.open?' · 1 open':''}`;
  const t=s.totals;$('s-audit').textContent=`${t.PASS} · ${t.WARN} · ${t.FAIL} · ${t.INFO||0}`;
  $('t-paths').replaceChildren(...s.paths.map(p=>{
    const share=el('div','bar');const i=el('i');i.style.width=Math.round((p.attribution||0)*100)+'%';share.append(i);
    const wrap=el('div');wrap.append(share,el('small','',pct(p.attribution)));
    const tr=row([{text:p.name,small:p.does},{node:tag(p.status,p.status.split(' ')[0])},{text:p.trades,cls:'num'},{text:pct(p.win_rate),cls:'num'},
      {text:cents(p.per_dollar),cls:'num',tone:p.per_dollar},{text:p.low==null?'—':`${cents(p.low)} to ${cents(p.high)}`,cls:'num'},
      {text:money(p.at_3),cls:'num',tone:p.at_3},{node:wrap},{text:p.win_streak,cls:'num'}]);
    if(p.key===s.chosen&&s.follows==='auto')tr.className='active';return tr;}));
  document.querySelectorAll('.cc-switch button').forEach(b=>b.classList.toggle('on',b.dataset.f===s.follows));
  $('t-check').replaceChildren(...s.checklist.map(c=>{const d=el('div','check');d.append(el('b',c.ok?'up':'down',c.ok?'✓':'✗'));
    const x=el('div');x.append(el('span','',c.item));if(!c.ok)x.append(el('small','',c.how));d.append(x);return d;}));
  const names={TREND:'TREND',LOOK:'LOOK FOR',CAUTION:'CAUTION',WATCH:'WATCH',PATH:'PATH'};
  $('t-read').replaceChildren(...s.read.map(r=>{const d=el('div','check');d.append(tag(names[r.kind]||r.kind,r.kind),el('span','',r.text));return d;}));
  $('t-rules').replaceChildren(...s.playbook.map(r=>row([{node:tag(r.status)},{text:r.title},{text:r.look},{text:r.action},{text:r.evidence},
    {text:r.live?`${r.live.right}/${r.live.rounds} right (${pct(r.live.rate)}) · ${r.live.verdict}`:(r.expect==null&&!['market_lag'].includes(r.id)?'standing rule':'no rounds yet')}])));
  const act=s.flags.filter(f=>f.status!=='INFO'),info=s.flags.filter(f=>f.status==='INFO');
  $('t-flags').replaceChildren(...(act.length?act.map(f=>row([{node:tag(f.status)},{text:f.name,small:f.detail},{text:f.clears}])):[row([{node:tag('PASS')},{text:'Nothing needs action'},{text:''}])]));
  $('t-info-sum').textContent=`${info.length} INFO lines: they clear by themselves with more data (tap to see)`;
  $('t-info').replaceChildren(...info.map(f=>row([{node:tag(f.status)},{text:f.name,small:f.detail},{text:f.clears}])));
  $('t-revert').replaceChildren(...s.revert.map(x=>el('li','',x)));
  $('t-rules-set').replaceChildren(...s.rules_set.map(x=>el('li','',x)));
  $('t-models').replaceChildren(...s.models.map(m=>row([{node:tag(m.on?'ON':'OFF',m.on?'ok':'IGNORE')},{text:m.name},{text:m.note}])));
}
document.querySelectorAll('.cc-switch button').forEach(b=>b.onclick=async()=>{
  try{await api('/api/live/follow/'+b.dataset.f,'POST');$('f-msg').textContent=' Saved. Real trading itself stays under its own switch.';load();}
  catch(e){$('f-msg').textContent=' '+e.message;}});
load();setInterval(load,10000);

$('cc-clear').onclick=async()=>{try{const r=await api('/api/clear-lock','POST');$('cc-lock-msg').textContent=`Done: ${r.approved} old requests approved, paper trading resumed.`;load();}
  catch(e){$('cc-lock-msg').textContent=e.message;}};
})();
