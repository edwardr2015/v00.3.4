import json, glob, numpy as np, math
from scipy.stats import norm
exec(open('/home/user/sims/fastfav.py').read().split("def trade(")[0])   # loads BRTI (live(t) = real-time view), markets with ptb
FEE=.11
def cost(p): return p+.01+FEE*p*(1-p)
def sig1(s,t):                                         # one-second volatility over the 15 min before real time t
    a=np.array([live(s+t-k) for k in range(900,-1,-1)]); r=np.diff(np.log(a)); return math.sqrt(np.mean(r*r))
def fair_up(m,t):
    """Official-rule chance of UP at real time t (seconds into round) from live prices, with the locked closing part."""
    s=m["start"]; left=300-t; sig=sig1(s,t); cur=live(s+t)
    if left>60: mu=cur; var=sig**2*((left-60)+20)
    else:
        known=[live(s+240+i) for i in range(int(t-240)+1)]; kn=len(known); u=60-kn
        mu=(sum(known)+u*cur)/60; var=(sig*cur)**2*0 + (sig**2)*(u/60)**2*u/3
        return float(norm.cdf((math.log(mu/m["ptb"]))/max(1e-9,math.sqrt(max(var,1e-12)))))
    return float(norm.cdf(math.log(mu/m["ptb"])/math.sqrt(var)))
def report(name,rows,split):
    for lab,rs in (("all",rows),("earlier",[r for r in rows if r[0]<split]),("later",[r for r in rows if r[0]>=split])):
        if not rs: print(f"   {lab}: no trades"); continue
        w=np.mean([r[1] for r in rs]); p=np.mean([r[3] for r in rs]); ret=np.mean([r[2] for r in rs])
        print(f"   {lab:7s}: {len(rs):4d} trades, won {w:.1%}, avg price {p:.2f}, per $1 {ret:+.3f}")
split=M[int(.6*len(M))]["start"]
# ---- Idea 1: opening gap. At ~0:20 the live price vs the 60-s-average price to beat; market price taken at the
#      first point after the start (about 0:30-0:59 real), i.e. cautious (the market has had time to react).
print("IDEA 1 - Opening gap: live BTC $G past the price to beat at 0:20, buy that side if the market still prices it <= cap")
for G in (20,40,60):
    for cap in (.60,.70):
        rows=[]
        for m in M:
            g=live(m["start"]+20)-m["ptb"]
            if abs(g)<G: continue
            side="UP" if g>0 else "DOWN"; up,dn=m["P"][0]; p=up if side=="UP" else dn
            if not .05<p<=cap: continue
            c=cost(p); win=(m["settlement"]==1)==(side=="UP"); rows.append((m["start"],win,((1-c) if win else -c)/c,p))
        print(f" gap>=${G}, pay <= {int(cap*100)}c:"); report("",rows,split)
# ---- Idea 2: last-minute lock-in. At ~4:30 our live official-rule chance >= X but market price (point ~4:30) <= cap.
print("\nIDEA 2 - Last-minute lock-in: at ~4:30 our live official-rule chance >= X, market price <= cap")
cache={}
for m in M:
    try: cache[m["slug"]]=fair_up(m,270)
    except Exception: pass
for X in (.95,.98,.99):
    for cap in (.90,.93,.96):
        rows=[]
        for m in M:
            f=cache.get(m["slug"])
            if f is None: continue
            up,dn=m["P"][240]
            for side,q,p in (("UP",f,up),("DOWN",1-f,dn)):
                if q>=X and .05<p<=cap:
                    c=cost(p); win=(m["settlement"]==1)==(side=="UP"); rows.append((m["start"],win,((1-c) if win else -c)/c,p))
        print(f" chance >= {X:.0%}, pay <= {int(cap*100)}c:"); report("",rows,split)
