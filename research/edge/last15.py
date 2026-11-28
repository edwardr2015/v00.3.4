import numpy as np, math
from scipy.stats import norm
exec(open('/home/user/sims/stress.py').read().split("OLD=load")[0])
M=load('/home/user/pm/markets.jsonl'); LAG[0]=0
print(f"{len(M)} rounds. Moment: 15 s before close.\n")
for gapmin in (10,20,40):
    n=flip=0; nA=flipA=0; avgwrong=0
    for m in M:
        s=m["start"]; e=s+300; ptb=m["ptb"]; up=m["settlement"]==1
        spot=px[int(e-15-T0)]
        g=spot-ptb
        if abs(g)<gapmin: continue
        n+=1; side_spot=g>0
        if side_spot!=up: flip+=1
        # official-style: 45 s already locked in the 60 s average + assume last 15 s stay at spot
        locked=np.mean([px[int(e-60+i-T0)] for i in range(45)]); est=(45*locked+15*spot)/60
        if (est>ptb)!=side_spot: avgwrong+=1
    print(f"Live price ${gapmin}+ past the line with 15 s left: {n} rounds, lost anyway {flip} ({flip/n:.1%}); "
          f"of those, the 60-s average was ALREADY on the other side in {avgwrong} rounds")
