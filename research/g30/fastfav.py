import json, glob, numpy as np, math
FEE=.11; LAG=25   # index-history labels run ~25-30 s late; using 25 means our "live" view is slightly stale (cautious)
pts={}
for f in glob.glob('/home/user/pm/brti-*.json'):
    for t,p in json.load(open(f)): pts[t]=p
ts=np.array(sorted(pts)); T0=ts[0]; N=ts[-1]-T0+1
px=np.full(N,np.nan); px[ts-T0]=[pts[t] for t in ts]
idx=np.where(~np.isnan(px),np.arange(N),0); np.maximum.accumulate(idx,out=idx); px=px[idx]
def live(t): return px[int(t+LAG-T0)]                     # BTC as known at real time t
M=[]
for l in open('/home/user/pm/markets.jsonl'):
    m=json.loads(l)
    if m["settlement"] not in (0,1) or not m["history"]: continue
    P={h["timestamp"]-m["start"]:(h.get("longPrice"),h.get("shortPrice")) for h in m["history"]}
    if any(P.get(k) is None or None in P.get(k) for k in (0,60,120)): continue
    s=m["start"]
    if s-200-T0<0 or s+400-T0>=N: continue
    m["P"]=P; m["ptb"]=np.mean([live(s-60+i) for i in range(60)]); M.append(m)
M.sort(key=lambda m:m["start"]); cut=int(.6*len(M))
def trade(m,G,MOM,w0,w1,lo,hi,price_mode):
    s=m["start"]
    for t in range(w0,w1+1,5):
        g=live(s+t)-m["ptb"]; d=live(s+t)-live(s+t-15)
        if abs(g)<G or (g>0)!=(d>0) or abs(d)<MOM: continue
        side="UP" if g>0 else "DOWN"
        a=m["P"][t//60*60-60 if t%60<30 and t>=60 else t//60*60-60 if t>=60 else 0]  # minute point before t (cheaper end)
        b=m["P"][(t//60)*60]                                                          # minute point after t
        pa=a[0] if side=="UP" else a[1]; pb=b[0] if side=="UP" else b[1]
        p=max(pa,pb) if price_mode=="cautious" else (pa+pb)/2
        if not lo<=p<=hi: return None
        c=p+.01+FEE*p*(1-p); win=(m["settlement"]==1)==(side=="UP")
        return win,((1-c) if win else -c)/c,p
    return None
def stats(ms,*a):
    r=[x for x in (trade(m,*a) for m in ms) if x]
    if not r: return None
    w=np.mean([x[0] for x in r]); p=np.mean([x[2] for x in r]); be=p+.01+FEE*p*(1-p)
    return len(r),w,be,np.mean([x[1] for x in r])
print(f"{len(M)} markets. 'Fast favourite': buy when live BTC is G$ past the price to beat AND still moving that way (last 15 s)")
res=[]
for mode in ("cautious","middle"):
    print(f"\n-- price assumption: {mode} --")
    for w0,w1,label in ((120,165,"2:00-2:45 in"),(60,165,"1:00-2:45 in")):
        for G in (10,20,30,50):
            for MOM in (0,5,10):
                A=stats(M[:cut],G,MOM,w0,w1,.70,.85,mode); B=stats(M[cut:],G,MOM,w0,w1,.70,.85,mode)
                if A and B and A[0]>=40:
                    res.append((mode,label,G,MOM,A,B))
                    print(f"  {label}, gap>=${G}, moving>=${MOM}: earlier {A[0]:4d} trades won {A[1]:.1%} (needs {A[2]:.1%}) {A[3]:+.3f}/$1 | later {B[0]:4d} won {B[1]:.1%} {B[3]:+.3f}/$1")
