"""Three edge tests on real recorded seconds: (1) does the market lag live BTC, (2) how wide is the spread,
(3) after a sharp BTC move, is the ask left below fair value long enough to buy?"""
import sqlite3, json, math, numpy as np
from scipy.stats import norm
DBS=["/home/user/live17/prophet.sqlite3","/home/user/live26/prophet.sqlite3","/home/user/live30/prophet.sqlite3"]
rows={}; ticks={}
for f in DBS:
    db=sqlite3.connect(f"file:{f}?mode=ro",uri=True)
    for t,c in db.execute("select time,consensus from feed_ticks where consensus is not null"): ticks[int(t)]=c
    for t,slug,el,book,ref in db.execute("select time,slug,elapsed,book,reference_price from fresh_recorder"):
        b=json.loads(book)
        if not b.get("bids") or not b.get("asks"): continue
        rows[round(t)]=dict(t=t,slug=slug,el=el,bid=b["bids"][0]["price"],ask=b["asks"][0]["price"])
# price to beat per round from verified markets / recorder opening
opens={}
for f in DBS:
    db=sqlite3.connect(f"file:{f}?mode=ro",uri=True)
    try:
        for slug,ptb in db.execute("select slug, opening from verified_markets"): opens[slug]=ptb
    except Exception: pass
    try:
        for slug,ptb in db.execute("select slug, opening_price from verified_markets"): opens.setdefault(slug,ptb)
    except Exception: pass
T=sorted(ticks)
def live(t):
    t=int(t)
    for k in range(4):
        if t-k in ticks: return ticks[t-k]
    return None
def fair(t,el,ptb):
    hist=[live(t-k) for k in range(300,-1,-1)]; hist=[h for h in hist if h]
    if len(hist)<100: return None
    r=np.diff(np.log(hist)); sig=math.sqrt(np.mean(r*r)); left=300-el; cur=live(t)
    if cur is None or left<=1: return None
    var=sig**2*((left-60)+20) if left>60 else sig**2*(left/60)**2*left/3
    return norm.cdf(math.log(cur/ptb)/math.sqrt(max(var,1e-12)))
pts=sorted(rows.values(),key=lambda r:r["t"])
print(f"Data: {len(ticks)} seconds of live BTC, {len(pts)} order-book snapshots, {len({p['slug'] for p in pts})} rounds, ptb known for {sum(p['slug'] in opens for p in pts)} snapshots")
# ---- Test 1: which delay best explains the market? market mid change over 10 s vs our fair-value change, fair computed from BTC L seconds earlier
def fair_at(t,el,ptb,L):
    return fair(t-L,el-L,ptb) if el-L>5 else None
P=[p for p in pts if opens.get(p["slug"]) and 30<p["el"]<260 and p["ask"]-p["bid"]<=.03]
idx={round(p["t"]):p for p in P}
res=[]
for L in range(0,31,3):
    x=[];y=[]
    for p in P:
        q=None
        for d in range(9,13):
            q=idx.get(round(p["t"])+d)
            if q and q["slug"]==p["slug"]: break
            q=None
        if not q: continue
        ptb=opens[p["slug"]]
        f0,f1=fair_at(p["t"],p["el"],ptb,L),fair_at(q["t"],q["el"],ptb,L)
        if f0 is None or f1 is None: continue
        x.append(f1-f0); y.append((q["bid"]+q["ask"])/2-(p["bid"]+p["ask"])/2)
    if len(x)>30: res.append((L,np.corrcoef(x,y)[0,1],len(x)))
print("\nTEST 1  Market price moves vs our live fair value computed from BTC L seconds EARLIER (10 s windows)")
for L,c,n in res: print(f"   BTC {L:2d}s earlier: match {c:+.2f}  ({n} windows)")
bestL=max(res,key=lambda r:r[1]); print(f"   -> the market moves most like BTC from {bestL[0]} s earlier")
# ---- Test 2: spread
sp=np.array([p["ask"]-p["bid"] for p in pts if 20<p["el"]<270])
print(f"\nTEST 2  Spread (ask minus bid): median {np.median(sp)*100:.0f}c, 1c {np.mean(sp<=.011):.0%} of the time, 2c {np.mean((sp>.011)&(sp<=.021)):.0%}, 3c+ {np.mean(sp>.021):.0%}")
print(f"        Buying at the bid instead of the ask would save about {np.median(sp)*100/2:.1f}-{np.median(sp)*100:.0f}c per share IF a seller fills you (not guaranteed)")
# ---- Test 3: stale price after sharp moves; edge = fair - ask - fee on the side BTC moved toward
ev=[]; allg=[]
for p in pts:
    ptb=opens.get(p["slug"])
    if not ptb or not 30<p["el"]<270: continue
    f=fair(p["t"],p["el"],ptb)
    if f is None: continue
    a,b=live(p["t"]),live(p["t"]-5)
    if not a or not b: continue
    mv=a-b
    for side,fs,ask in (("UP",f,p["ask"]),("DOWN",1-f,round(1-p["bid"],2))):
        edge=fs-ask-.11*ask*(1-ask)
        allg.append(edge)
        if abs(mv)>=15 and (mv>0)==(side=="UP"): ev.append((edge,p["slug"],p["el"],side,mv,ask,fs))
allg=np.array(allg)
print(f"\nTEST 3  After sharp moves (BTC moved $15+ in 5 s): {len(ev)} snapshots")
if ev:
    e=np.array([x[0] for x in ev])
    print(f"        ask BELOW our fair value after fee in {np.mean(e>0):.0%} of them; by 3c+ in {np.mean(e>.03):.0%}; median gap {np.median(e)*100:+.1f}c")
print(f"        For comparison, all snapshots: ask below fair by 3c+ {np.mean(allg>.03):.1%} of the time, median {np.median(allg)*100:+.1f}c")

# ---- Reality check: would buying those asks actually have made money? (official outcomes)
out={}
for f in DBS:
    db=sqlite3.connect(f"file:{f}?mode=ro",uri=True)
    for slug,o in db.execute("select slug,outcome from verified_markets"): out[slug]=o
def pnl(lst):
    seen={}; 
    for edge,slug,el,side,mv,ask,fs in lst:
        if slug in out and (slug,side) not in seen: seen[(slug,side)]=(ask,out[slug]==side,el)   # first chance per round only
    if not seen: return "none"
    w=[1/ (a+.11*a*(1-a))*(1 if win else 0)-1 for a,win,_ in seen.values()]
    return f"{len(seen)} trades (one per round), won {sum(x>0 for x in w)}, profit per $1 staked {np.mean(w)*100:+.0f}c"
print("\nREALITY CHECK against official results")
print("   Sharp-move buys:", pnl(ev))
cheap=[]
for p in pts:
    ptb=opens.get(p["slug"])
    if not ptb or not 30<p["el"]<270: continue
    f=fair(p["t"],p["el"],ptb)
    if f is None: continue
    for side,fs,ask in (("UP",f,p["ask"]),("DOWN",1-f,round(1-p["bid"],2))):
        e=fs-ask-.11*ask*(1-ask)
        if e>.05 and .05<ask<.95: cheap.append((e,p["slug"],p["el"],side,0,ask,fs))
print("   Any time ask is 5c+ below our fair value:", pnl(cheap))
