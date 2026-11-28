import numpy as np
exec(open('/home/user/sims/stress.py').read().split("OLD=load")[0])
M=load('/home/user/pm/markets.jsonl')
print(f"{len(M)} rounds")
for left in (60,45,30,15):
    rows=[]
    for m in M:
        s=m["start"]; e=s+300; ptb=m["ptb"]; up=m["settlement"]==1
        spot=px[int(e-left-T0)]; k=60-left
        proj=(sum(px[int(e-60+i-T0)] for i in range(k))+left*spot)/60 if k else spot
        rows.append((abs(proj-ptb),(proj>ptb)!=up))
    r=np.array(rows)
    out=[]
    for lo,hi in ((0,15),(15,30),(30,60),(60,1e9)):
        sel=(r[:,0]>=lo)&(r[:,0]<hi); out.append(f"${lo:.0f}-{'' if hi>1e8 else f'{hi:.0f}'}: loses {r[sel,1].mean():5.1%} ({sel.sum()})")
    print(f"{left:2d} s left, projected 60-s average distance from line -> "+" | ".join(out))
