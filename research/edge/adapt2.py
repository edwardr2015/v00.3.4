import numpy as np, math, json, datetime as dt
R=np.load('/home/user/sims/adapt_R.npy')
names=["G30 70-85c","G30 70-92c","Big jump","Big jump $20","Opening gap"]
starts=json.load(open('/home/user/sims/adapt_curves.json'))["starts"]
def run(W,minn=30,ranked=True,lo=0,hi=None,haircut=1.0):
    hi=hi or len(R); cash=50.;peak=50;dd=0;t=[];ch={n:0 for n in names};hist={n:[] for n in names};curve=[]
    for i in range(hi):
        ok=[]
        for j,n in enumerate(names):
            h=np.array(hist[n][-W:])
            if len(h)>=minn:
                v=h.mean()-haircut*h.std()/math.sqrt(len(h))
                if v>0: ok.append((v,j))
        ok.sort(reverse=True)
        if not ranked: ok=ok[:1]
        if i>=lo:
            for v,j in ok:
                if not np.isnan(R[i,j]) and cash>=3:
                    cash+=3*R[i,j]; t.append(R[i,j]); ch[names[j]]+=1; peak=max(peak,cash); dd=max(dd,peak-cash); break
            curve.append(cash)
        for k,n in enumerate(names):
            if not np.isnan(R[i,k]): hist[n].append(R[i,k])
    t=np.array(t); se=t.std()/math.sqrt(len(t)) if len(t) else 0
    return cash,t,dd,ch,curve,se
def show(label,r):
    cash,t,dd,ch,_,se=r
    top=", ".join(f"{k} {v}" for k,v in sorted(ch.items(),key=lambda x:-x[1]) if v)
    print(f"{label:38s} ${cash:6.2f} | {len(t):4d} trades {t.mean()*100:+5.1f}c per $1 (range {100*(t.mean()-2*se):+.0f} to {100*(t.mean()+2*se):+.0f}) | worst drop ${dd:5.2f} | {top}")
print("ADAPTIVE, falls back to the next working path when the top one has no trade this round")
for W in (100,200,400): show(f"  careful+fallback, last {W}",run(W))
for hc in (0.5,2.0): show(f"  last 200, haircut x{hc}",run(200,haircut=hc))
half=len(R)//2
f=lambda i:dt.datetime.fromtimestamp(starts[i],dt.timezone.utc).strftime('%b %d')
print(f"\nSPLIT CHECK (memory carries over, money restarts at $50): first half {f(0)}-{f(half-1)} vs second half {f(half)}-{f(len(R)-1)}")
for W in (100,200,400):
    show(f"  last {W}, first half",run(W,hi=half)); show(f"  last {W}, second half",run(W,lo=half))
json.dump(dict(adaptive=run(200)[4],starts=starts),open('/home/user/sims/adapt_best.json','w'))
