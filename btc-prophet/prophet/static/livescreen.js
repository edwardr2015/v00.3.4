'use strict';
(function(){ // 2.6.13: own scope, so this page and the one-page app can load several scripts
const $=id=>document.getElementById(id);
const money=n=>n==null?'—':(n<0?'-$':'$')+Math.abs(n).toFixed(2);
const usd=n=>n==null?'—':'$'+n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const cents=n=>n==null?'—':Math.round(n*100)+'¢';
let series=[],slug=null,lastWins=null;
async function getJSON(u){const r=await fetch(u,{credentials:'same-origin'});if(r.status===401){location.href='/login?next=/live';throw Error('login');}return r.json();}
function tone(el,n){el.classList.remove('up','down');if(n>0)el.classList.add('up');if(n<0)el.classList.add('down');}
function draw(s){
  const c=$('ls-chart'),dpr=window.devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;
  c.width=w*dpr;c.height=h*dpr;const g=c.getContext('2d');g.scale(dpr,dpr);g.clearRect(0,0,w,h);
  if(!s.start||!series.length||s.price_to_beat==null){g.fillStyle='#8796ab';g.font='14px sans-serif';g.fillText('Waiting for live prices…',16,30);return;}
  const vals=series.map(p=>p[1]).concat([s.price_to_beat]);let lo=Math.min(...vals),hi=Math.max(...vals);const pad=Math.max(8,(hi-lo)*.15);lo-=pad;hi+=pad;
  const X=t=>12+(w-24)*Math.min(1,Math.max(0,(t-s.start)/300)),Y=v=>h-16-(h-32)*(v-lo)/(hi-lo);
  g.strokeStyle='#e8b45a';g.setLineDash([6,5]);g.lineWidth=1.5;g.beginPath();g.moveTo(12,Y(s.price_to_beat));g.lineTo(w-12,Y(s.price_to_beat));g.stroke();g.setLineDash([]);
  g.fillStyle='#e8b45a';g.font='12px sans-serif';g.fillText('price to beat '+usd(s.price_to_beat),16,Y(s.price_to_beat)-6);
  g.lineWidth=2;g.lineJoin='round';g.beginPath();series.forEach(([t,v],i)=>{const x=X(t),y=Y(v);i?g.lineTo(x,y):g.moveTo(x,y);});
  const last=series[series.length-1][1];g.strokeStyle=last>=s.price_to_beat?'#2fd08a':'#ff5d73';g.stroke();
  for(let m=1;m<5;m++){g.fillStyle='#1f2b3d';g.fillRect(X(s.start+m*60),0,1,h);}
}
async function tick(){
  let s;try{s=await getJSON('/api/live-screen');}catch(e){return;}
  if(s.slug!==slug){slug=s.slug;series=[];}
  series=(s.history||[]).slice();                       // the whole round so far, from the server
  if(s.live_price!=null)series.push([s.now,s.live_price]);
  const real=s.live_mode==='LIVE'||s.real.trades>0, acct=real?s.real:(s.scalp||{});
  const wins=acct.wins||0,losses=acct.losses||0;
  $('t-mode').textContent=real?'Real money · bot cash':'Real money (off) · bot cash';$('t-cash').textContent=money(s.real.cash);
  $('t-wl').textContent=`${wins} / ${losses}`;$('t-pct').textContent=wins+losses?(100*wins/(wins+losses)).toFixed(1)+'%':'—';
  $('t-pnl').textContent=money(real?s.real.pnl:(s.scalp?s.scalp.net:null));tone($('t-pnl'),real?s.real.pnl:(s.scalp&&s.scalp.net));
  $('t-paper').textContent=s.scalp?`${money(s.scalp.balance)} · ${s.scalp.wins}W ${s.scalp.losses}L`:'—';
  const d=s.decision||{text:'WAITING'};const dt=$('d-text');dt.textContent=d.text==='UP'?'▲ UP':d.text==='DOWN'?'▼ DOWN':d.text;dt.className='ls-decision '+d.text;$('d-note').textContent=d.note||'';
  $('d-timer').textContent=s.left==null?'—':`${Math.floor(Math.max(0,s.left)/60)}:${String(Math.floor(Math.max(0,s.left)%60)).padStart(2,'0')}`;
  $('p-ptb').textContent=usd(s.price_to_beat);$('p-live').textContent=usd(s.live_price);
  $('p-gap').textContent=s.gap==null?'—':(s.gap>=0?'+':'-')+'$'+Math.abs(s.gap).toFixed(2);tone($('p-gap'),s.gap);
  const p=s.position;
  $('x-shares').textContent=p?`${p.side} · ${(+p.shares).toFixed(2)}`:'—';$('x-entry').textContent=p?cents(p.entry):'—';$('x-now').textContent=p?cents(p.now):'—';
  const pl=p&&p.now!=null&&p.entry!=null?(p.now-p.entry)*p.shares:(p?p.pnl:null);$('x-pl').textContent=money(pl);tone($('x-pl'),pl);
  $('s-cur').textContent=s.streak.current;$('s-long').textContent=s.streak.longest;
  const rows=[['Sim book (what real money would do)',s.sim?`${money(s.sim.cash)} · ${s.sim.wins}W ${s.sim.losses}L · ${money(s.sim.pnl)}`:'—'],['Real money',s.real.trades?`${money(s.real.cash)} · ${s.real.wins}W ${s.real.losses}L`:'not trading'],
    ['Fast favourite · take profit',s.scalp?`${money(s.scalp.balance)} · ${s.scalp.wins}W ${s.scalp.losses}L · ${money(s.scalp.net)}`:'—'],
    ['Fast favourite · hold',s.hold?`${money(s.hold.balance)} · ${s.hold.wins}W ${s.hold.losses}L · ${money(s.hold.net)}`:'—'],
    ['Adaptive · danger exit',s.adaptive?`${money(s.adaptive.balance)} · ${s.adaptive.wins}W ${s.adaptive.losses}L · today ${money(s.adaptive.today)} (at $25 trades ${money(s.adaptive.today*25/3)})`:'—'],
    ['Adaptive · hold',s.adaptive_hold?`${money(s.adaptive_hold.balance)} · ${s.adaptive_hold.wins}W ${s.adaptive_hold.losses}L · today ${money(s.adaptive_hold.today)}`:'—'],
    ['G30 wide 70–92¢',s.wide?`${money(s.wide.balance)} · ${s.wide.wins}W ${s.wide.losses}L · ${money(s.wide.net)}`:'—'],
    ['Big jump',s.jump?`${money(s.jump.balance)} · ${s.jump.wins}W ${s.jump.losses}L · ${money(s.jump.net)}`:'—'],
    ['Main $1,000 paper',s.main?`${money(s.main.balance)} · net ${money(s.main.net)}`:'—']];
  $('ls-accounts').replaceChildren(...rows.map(([a,b])=>{const r=document.createElement('div');r.className='ls-row';const x=document.createElement('span');x.textContent=a;const y=document.createElement('b');y.textContent=b;r.append(x,y);return r;}));
  if(lastWins!=null&&wins>lastWins)celebrate();lastWins=wins;
  const v=s.volatility,icon={CALM:'● ',NORMAL:'● ',WILD:'▲ ',EXTREME:'⚠ ',LEARNING:'… '};
  $('v-level').textContent=v?(icon[v.level]||'')+v.level:'—';$('v-level').className=v?v.level:'';
  $('v-move').textContent=v?`BTC moves about $${v.move.toFixed(0)} per 5 min`+(v.rank!=null?` · wilder than ${Math.round(v.rank*100)}% of today`:''):'—';
  $('v-note').textContent=v?v.note+(v.lead_moves!=null?` · lead now ${v.lead_moves} typical moves`:''):'Waiting for 2 minutes of live prices';
  const tag={TREND:'TREND',LOOK:'LOOK FOR',CAUTION:'CAUTION',WATCH:'WATCH',PATH:'PATH'};
  $('ls-read').replaceChildren(...(s.market_read||[]).map(l=>{const d=document.createElement('div');d.className='ls-line';
    const t=document.createElement('span');t.className='ls-tag '+l.kind;t.textContent=tag[l.kind]||l.kind;const x=document.createElement('span');x.textContent=l.text;d.append(t,x);return d;}));
  meter(s);
  draw(s);
}
function meter(s){
  const pos=p=>`${Math.round((1-Math.min(.99,Math.max(.01,p)))*100)}%`;   // UP at the top, DOWN at the bottom
  const bot=s.meter,mkt=s.market_up;
  $('m-bot').hidden=bot==null;$('m-mkt').hidden=mkt==null;
  if(bot!=null)$('m-bot').style.top=`calc(${pos(bot)} - 2px)`;
  if(mkt!=null)$('m-mkt').style.top=`calc(${pos(mkt)} - 1px)`;
  const say=p=>p==null?'—':p>=.5?`UP ${Math.round(p*100)}%`:`DOWN ${Math.round((1-p)*100)}%`;
  $('m-lbl').textContent=`Bot: ${say(bot)} · Market: ${say(mkt)}`;
}
function celebrate(){const w=$('ls-win');w.hidden=false;WinSound.play(20).catch(()=>{});setTimeout(()=>{w.hidden=true;},6000);}
WinSound.onChange(on=>{$('ls-sound').textContent=on?'🔊 Win sound on':'🔊 Enable win sound';});
$('ls-sound').onclick=()=>WinSound.unlock();$('ls-test').onclick=async()=>{await WinSound.unlock();celebrate();};
$('ls-win').onclick=()=>{$('ls-win').hidden=true;WinSound.stop();};
if(new URLSearchParams(location.search).get('stream')==='1')document.body.classList.add('stream');
tick();setInterval(tick,1000);window.addEventListener('resize',()=>tick());
})();
