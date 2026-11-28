"""Stress test: G30 fast favourite (hold), big jump, opening gap. Worse prices, slower feed, changed settings,
new unseen days, and a $50 / $3 bankroll Monte Carlo."""
import json, glob, math, numpy as np
from scipy.stats import norm
FEE=.11
pts={}
for f in glob.glob('/home/user/pm/brti-*.json'):
    try: data=json.load(open(f))
    except ValueError: continue
    for t,p in data: pts[t]=p
ts=np.array(sorted(pts)); T0=ts[0]; N=ts[-1]-T0+1
px=np.full(N,np.nan); px[ts-T0]=[pts[t] for t in ts]
idx=np.where(~np.isnan(px),np.arange(N),0); np.maximum.accumulate(idx,out=idx); px=px[idx]
have=np.zeros(N,bool); have[ts-T0]=True; cov=np.cumsum(have)
LAG=[3]
def live(t): return px[int(t-LAG[0]-T0)]
def load(fn):
    M=[]
    for l in open(fn):
        try: m=json.loads(l)
        except ValueError: continue
        if m.get("settlement") not in (0,1) or not m.get("history"): continue
        P={h["timestamp"]-m["start"]:(h.get("longPrice"),h.get("shortPrice")) for h in m["history"]}
        if any(P.get(k) is None or None in P.get(k) for k in (0,60,120,180,240)): continue
        s=m["start"]
        if s-700-T0<0 or s+400-T0>=N: continue
        if cov[s+300-T0]-cov[s-700-T0]<900: continue          # need real BTC seconds for this round
        m["P"]=P; m["ptb"]=np.mean([px[int(s-60+i-T0)] for i in range(60)]); M.append(m)
    M.sort(key=lambda m:m["start"]); return M
OLD=load('/home/user/pm/markets.jsonl'); NEW=load('/home/user/pm/markets-more.jsonl')
def fair(m,t):
    s=m["start"]; a=np.array([live(s+t-k) for k in range(600,-1,-1)]); r=np.diff(np.log(a)); sig=math.sqrt(np.mean(r*r))
    left=300-t; var=sig**2*((left-60)+20) if left>60 else sig**2*(left/60)**2*left/3
    return norm.cdf(math.log(live(s+t)/m["ptb"])/math.sqrt(max(var,1e-12)))
def res(p,win,slip):
    c=p+slip+FEE*p*(1-p); return ((1-c) if win else -c)/c
def g30(m,slip,G=30,MOM=5,lo=.70,hi=.85):
    s=m["start"]
    for t in range(60,166,5):
        g=live(s+t)-m["ptb"]; d=live(s+t)-live(s+t-15)
        if abs(g)<G or (g>0)!=(d>0) or abs(d)<MOM: continue
        side=0 if g>0 else 1; a=m["P"][(t//60)*60]; b=m["P"][(t//60+1)*60] if (t//60+1)*60 in m["P"] else a
        p=(a[side]+b[side])/2
        if not lo<=p<=hi: return None
        return res(p,(m["settlement"]==1)==(side==0),slip)
def jump(m,slip,MV=25,E=.03):
    s=m["start"]
    for t in (60,120,180,240):
        mv=live(s+t)-live(s+t-10)
        if abs(mv)<MV: continue
        side=0 if mv>0 else 1; p=m["P"][t][side]
        if not .05<p<.95: continue
        f=fair(m,t); fs=f if side==0 else 1-f
        if fs-(p+slip+FEE*p*(1-p))<E: continue
        return res(p,(m["settlement"]==1)==(side==0),slip)
def gap(m,slip,G=40,cap=.70):
    s=m["start"]; g=live(s+15)-m["ptb"]
    if abs(g)<G: return None
    side=0 if g>0 else 1; p=m["P"][0][side]
    if not .05<p<=cap: return None
    return res(p,(m["settlement"]==1)==(side==0),slip)
def summ(r):
    r=np.array([x for x in r if x is not None])
    if len(r)<5: return f"{len(r):4d} trades"
    se=r.std()/math.sqrt(len(r)); w=np.mean(r>0)
    return f"{len(r):4d} trades, won {w:.0%}, {r.mean()*100:+5.1f}c per $1 (range {100*(r.mean()-2*se):+.0f} to {100*(r.mean()+2*se):+.0f})"
def mc(r,trades=200,runs=20000,seed=1):
    r=np.array([x for x in r if x is not None]); rng=np.random.default_rng(seed)
    end=[];bust=0;dd=[]
    for _ in range(runs):
        cash=50.0;peak=50.0;worst=0
        for x in rng.choice(r,trades):
            if cash<3: bust+=1; break
            cash+=3*x; peak=max(peak,cash); worst=max(worst,peak-cash)
        end.append(cash); dd.append(worst)
    end=np.array(end)
    return f"after {trades} trades: median ${np.median(end):.0f}, ends below $50 {np.mean(end<50):.0%}, goes broke {bust/runs:.0%}, typical worst drop ${np.median(dd):.0f}"
S={"G30 fast favourite (hold)":g30,"Big jump":jump,"Opening gap":gap}
print(f"Past rounds: {len(OLD)} (Nov 1-18, used to design)  |  NEW unseen rounds: {len(NEW)} (Oct 20-31 / Nov 18-28)\n")
for name,fn in S.items():
    print(f"=== {name} ===")
    print(f"  base            Nov 1-18: {summ([fn(m,.005) for m in OLD])}")
    print(f"  base            UNSEEN  : {summ([fn(m,.005) for m in NEW])}")
    for slip in (.015,.025):
        print(f"  worse price +{slip*100-.5:.0f}c  all     : {summ([fn(m,slip) for m in OLD+NEW])}")
    for lag in (8,15):
        LAG[0]=lag; print(f"  feed {lag:2d} s late  all     : {summ([fn(m,.005) for m in OLD+NEW])}")
    LAG[0]=3
    allr=[fn(m,.005) for m in OLD+NEW]
    print(f"  $50 bankroll, $3 trades, {mc(allr)}")
    print()
print("=== Changed settings (all rounds) ===")
for G in (20,40): print(f"  G30 gap ${G}            : {summ([g30(m,.005,G=G) for m in OLD+NEW])}")
for lo,hi in ((.60,.85),(.70,.92)): print(f"  G30 price {lo:.2f}-{hi:.2f}   : {summ([g30(m,.005,lo=lo,hi=hi) for m in OLD+NEW])}")
for MV in (20,30,40): print(f"  Big jump ${MV}+          : {summ([jump(m,.005,MV=MV) for m in OLD+NEW])}")
for E in (0,.10): print(f"  Big jump edge {E*100:.0f}c+     : {summ([jump(m,.005,E=E) for m in OLD+NEW])}")
for G in (30,60): print(f"  Opening gap ${G}         : {summ([gap(m,.005,G=G) for m in OLD+NEW])}")
