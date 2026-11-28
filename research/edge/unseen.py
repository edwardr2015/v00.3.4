import numpy as np, math, json
exec(open('/home/user/sims/adapt2.py').read().split("def show")[0])
seen={json.loads(l)["slug"] for l in open('/home/user/pm/markets.jsonl')}
exec(open('/home/user/sims/stress.py').read().split("OLD=load")[0])
ALL=sorted(load('/home/user/pm/markets.jsonl')+load('/home/user/pm/markets-more.jsonl'),key=lambda m:m["start"])
assert len(ALL)==len(R)
U=np.array([m["slug"] not in seen for m in ALL])
print(f"{len(R)} rounds; UNSEEN (never used to design anything): {U.sum()}")
def per(rule_col):
    r=R[U,rule_col]; r=r[~np.isnan(r)]; se=r.std()/math.sqrt(len(r))
    return f"{len(r):4d} trades {r.mean()*100:+5.1f}c per $1 (range {100*(r.mean()-2*se):+.0f} to {100*(r.mean()+2*se):+.0f})"
print("\nFIXED paths, unseen rounds only:")
for j,n in enumerate(names): print(f"  {n:14s} {per(j)}")
def adapt_unseen(W,hc):
    cash=50.;peak=50;dd=0;t=[];ch={n:0 for n in names};hist={n:[] for n in names}
    for i in range(len(R)):
        ok=[]
        for j,n in enumerate(names):
            h=np.array(hist[n][-W:])
            if len(h)>=30:
                v=h.mean()-hc*h.std()/math.sqrt(len(h))
                if v>0: ok.append((v,j))
        ok.sort(reverse=True)
        if U[i]:
            for v,j in ok:
                if not np.isnan(R[i,j]) and cash>=3:
                    cash+=3*R[i,j]; t.append(R[i,j]); ch[names[j]]+=1; peak=max(peak,cash); dd=max(dd,peak-cash); break
        for k,n in enumerate(names):
            if not np.isnan(R[i,k]): hist[n].append(R[i,k])
    t=np.array(t); se=t.std()/math.sqrt(len(t)) if len(t) else 0
    top=", ".join(f"{k} {v}" for k,v in sorted(ch.items(),key=lambda x:-x[1]) if v)
    return f"${cash:6.2f} | {len(t):4d} trades {t.mean()*100 if len(t) else 0:+5.1f}c per $1 (range {100*(t.mean()-2*se) if len(t) else 0:+.0f} to {100*(t.mean()+2*se) if len(t) else 0:+.0f}) | worst drop ${dd:5.2f} | {top}"
print("\nADAPTIVE, money counted on unseen rounds only ($50 start):")
for W in (100,200,400):
    for hc in (1.0,2.0): print(f"  last {W}, margin x{hc}: {adapt_unseen(W,hc)}")
