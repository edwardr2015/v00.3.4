import numpy as np, math
from scipy.stats import norm
src=open('/home/user/sims/fastfav.py').read().split("def trade(")[0].replace("LAG=25","LAG=3")
exec(src)
def fair(m,t):
    s=m["start"]; a=np.array([live(s+t-k) for k in range(600,-1,-1)]); r=np.diff(np.log(a)); sig=math.sqrt(np.mean(r*r))
    left=300-t; var=sig**2*((left-60)+20) if left>60 else sig**2*(left/60)**2*left/3
    return norm.cdf(math.log(live(s+t)/m["ptb"])/math.sqrt(max(var,1e-12)))
def run(ms,MV,EDGE,W=10):
    r=[]
    for m in ms:
        s=m["start"]
        for t in (60,120,180,240):
            if t not in m["P"] or None in m["P"][t]: continue
            mv=live(s+t)-live(s+t-W)
            if abs(mv)<MV: continue
            side="UP" if mv>0 else "DOWN"; p=m["P"][t][0 if side=="UP" else 1]
            if not .05<p<.95: continue
            f=fair(m,t); fs=f if side=="UP" else 1-f
            c=p+.005+FEE*p*(1-p)
            if fs-c<EDGE: continue
            win=(m["settlement"]==1)==(side=="UP"); r.append(((1-c) if win else -c)/c); break
    if len(r)<10: return f"{len(r)} trades"
    r=np.array(r); se=r.std()/math.sqrt(len(r))
    return f"{len(r):4d} trades, profit per $1 {r.mean()*100:+5.1f}c (range {100*(r.mean()-2*se):+.0f} to {100*(r.mean()+2*se):+.0f})"
print(f"{len(M)} past rounds. Buy the side BTC just jumped toward, at the market's minute price +0.5c, if our fair value beats it")
for MV in (10,15,25):
    for E in (0,.03,.05,.10):
        print(f"BTC moved ${MV}+ in 10 s, our edge {E*100:.0f}c+: earlier {run(M[:cut],MV,E)} | later {run(M[cut:],MV,E)}")
