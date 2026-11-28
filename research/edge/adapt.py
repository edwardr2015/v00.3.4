"""Adaptive bot: every round it looks at how each strategy has done RECENTLY (only rounds already settled),
picks the best one if it is making money, otherwise sits out. $50 start, $3 trades, never tops up."""
import numpy as np, math, json
exec(open('/home/user/sims/stress.py').read().split("S={")[0])
ALL=sorted(OLD+NEW,key=lambda m:m["start"])
STRATS={"G30 70-85c":lambda m:g30(m,.005),"G30 70-92c":lambda m:g30(m,.005,hi=.92),
        "Big jump":lambda m:jump(m,.005),"Big jump $20":lambda m:jump(m,.005,MV=20),"Opening gap":lambda m:gap(m,.005)}
names=list(STRATS)
R=np.full((len(ALL),len(names)),np.nan)
for i,m in enumerate(ALL):
    for j,n in enumerate(names):
        x=STRATS[n](m)
        if x is not None: R[i,j]=x
np.save('/home/user/sims/adapt_R.npy',R)
def run(pick):
    cash=50.0; peak=50; dd=0; trades=[]; chosen={n:0 for n in names}; curve=[cash]
    hist={n:[] for n in names}
    for i in range(len(ALL)):
        j=pick(hist)
        if j is not None and not np.isnan(R[i,j]) and cash>=3:
            cash+=3*R[i,j]; trades.append(R[i,j]); chosen[names[j]]+=1
            peak=max(peak,cash); dd=max(dd,peak-cash)
        for k,n in enumerate(names):                    # every strategy is shadow-tracked after the round settles
            if not np.isnan(R[i,k]): hist[n].append(R[i,k])
        curve.append(cash)
    t=np.array(trades)
    return cash,t,dd,chosen,curve
def recent(W,need=0.0,minn=20):
    def pick(hist):
        best=None;bv=need
        for j,n in enumerate(names):
            h=hist[n][-W:]
            if len(h)>=minn and np.mean(h)>bv: best,bv=j,np.mean(h)
        return best
    return pick
def careful(W,minn=30):                                 # only if recent average is above zero even after a 1-standard-error haircut
    def pick(hist):
        best=None;bv=0
        for j,n in enumerate(names):
            h=np.array(hist[n][-W:])
            if len(h)>=minn:
                v=h.mean()-h.std()/math.sqrt(len(h))
                if v>bv: best,bv=j,v
        return best
    return pick
def fixed(j): return lambda hist:j
def show(label,r):
    cash,t,dd,ch,_=r
    pr=f"{t.mean()*100:+5.1f}c per $1" if len(t) else "  n/a"
    top=", ".join(f"{k} {v}" for k,v in sorted(ch.items(),key=lambda x:-x[1]) if v)
    print(f"{label:34s} ${cash:6.2f} | {len(t):4d} trades {pr} | worst drop ${dd:5.2f} | {top}")
d0=ALL[0]["start"]; d1=ALL[-1]["start"]
import datetime as dt
f=lambda s:dt.datetime.fromtimestamp(s,dt.timezone.utc).strftime('%b %d')
print(f"{len(ALL)} real rounds in time order, {f(d0)} to {f(d1)}. Start $50, $3 per trade, one trade per round max.\n")
print("FIXED (always the same path)")
for j,n in enumerate(names): show("  "+n,run(fixed(j)))
print("\nADAPTIVE (picks the path that is working lately, skips if none is)")
curves={}
for W in (50,100,200,400):
    r=run(recent(W)); show(f"  best of last {W} trades",r); curves[f"recent{W}"]=r[4]
for W in (100,200,400):
    r=run(careful(W)); show(f"  careful, last {W} trades",r); curves[f"careful{W}"]=r[4]
for j,n in enumerate(names): curves["fixed:"+n]=run(fixed(j))[4]
json.dump(dict(curves=curves,starts=[m["start"] for m in ALL]),open('/home/user/sims/adapt_curves.json','w'))
