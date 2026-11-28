import numpy as np, json, math, datetime as dt
exec(open('/home/user/sims/stress.py').read().split("OLD=load")[0])
seen={json.loads(l)["slug"] for l in open('/home/user/pm/markets.jsonl')}
ALL=sorted(load('/home/user/pm/markets.jsonl')+load('/home/user/pm/markets-more.jsonl'),key=lambda m:m["start"])
U=np.array([m["slug"] not in seen for m in ALL]); up=np.array([m["settlement"]==1 for m in ALL])
print(f"{len(ALL)} rounds: A = Nov 1-18 ({(~U).sum()}), B = unseen Oct 22-31 + Nov 18-28 ({U.sum()})\n")
def pr(p,win): c=p+.005+FEE*p*(1-p); return ((1-c) if win else -c)/c
def fmt(x):
    x=np.array(x); 
    if len(x)<30: return f"{len(x):4d} n/a"
    se=x.std()/math.sqrt(len(x)); return f"{len(x):4d} {x.mean()*100:+5.1f}c±{2*se*100:.0f}"
print("1) BUY A SIDE AT THE MARKET PRICE, by price and minute (profit per $1 after fee+0.5c)   A | B")
for k in (0,60,120,180,240):
    line=[]
    for lo,hi in ((.05,.2),(.2,.4),(.4,.6),(.6,.8),(.8,.9),(.9,.97)):
        a=[];b=[]
        for i,m in enumerate(ALL):
            if k not in m["P"]: continue
            for side,p in ((0,m["P"][k][0]),(1,m["P"][k][1])):
                if p is not None and lo<=p<hi:
                    (b if U[i] else a).append(pr(p,up[i]==(side==0)))
        line.append(f"{lo:.2f}-{hi:.2f}: {fmt(a)} | {fmt(b)}")
    print(f"  minute {k//60}: "+"\n            ".join(line))
print("\n2) UP RATE (does BTC drift?)")
print(f"  A {up[~U].mean():.1%}  B {up[U].mean():.1%}")
print("\n3) SAME AS LAST ROUND? (streaks)")
same=np.array([up[i]==up[i-1] for i in range(1,len(up))]); Uu=U[1:]
print(f"  A {same[~Uu].mean():.1%}  B {same[Uu].mean():.1%}  (50% = no pattern)")
print("\n4) BY HOUR (US Eastern): UP rate and 'buy the favourite at minute 2' profit, A | B")
for h0 in range(0,24,3):
    a=[];b=[];ua=[];ub=[]
    for i,m in enumerate(ALL):
        h=(dt.datetime.fromtimestamp(m["start"],dt.timezone.utc).hour-5)%24
        if not h0<=h<h0+3: continue
        (ub if U[i] else ua).append(up[i])
        p=m["P"][120][0]; side=0 if p>=.5 else 1; q=m["P"][120][side]
        if q is not None and .5<=q<.97: (b if U[i] else a).append(pr(q,up[i]==(side==0)))
    print(f"  {h0:02d}-{h0+3:02d}h: UP {np.mean(ua):.0%}|{np.mean(ub):.0%}  favourite {fmt(a)} | {fmt(b)}")
print("\n5) CALM vs WILD (last 10 min BTC volatility): buy favourite at minute 2, A | B")
vol=[];rows=[]
for i,m in enumerate(ALL):
    s=m["start"]; a=px[int(s-600-T0):int(s-T0)]; r=np.diff(np.log(a)); vol.append(r.std())
vol=np.array(vol); qs=np.quantile(vol,[.33,.67])
for name,sel in (("calm",vol<qs[0]),("medium",(vol>=qs[0])&(vol<qs[1])),("wild",vol>=qs[1])):
    a=[];b=[]
    for i,m in enumerate(ALL):
        if not sel[i]: continue
        p=m["P"][120][0]; side=0 if p>=.5 else 1; q=m["P"][120][side]
        if q is not None and .5<=q<.97: (b if U[i] else a).append(pr(q,up[i]==(side==0)))
    print(f"  {name:6s}: {fmt(a)} | {fmt(b)}")
print("\n6) WEEKEND vs WEEKDAY: buy favourite at minute 2, A | B")
for name,wk in (("weekday",False),("weekend",True)):
    a=[];b=[]
    for i,m in enumerate(ALL):
        d=dt.datetime.fromtimestamp(m["start"]-5*3600,dt.timezone.utc).weekday()
        if (d>=5)!=wk: continue
        p=m["P"][120][0]; side=0 if p>=.5 else 1; q=m["P"][120][side]
        if q is not None and .5<=q<.97: (b if U[i] else a).append(pr(q,up[i]==(side==0)))
    print(f"  {name}: {fmt(a)} | {fmt(b)}")
