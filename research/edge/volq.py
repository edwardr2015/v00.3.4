import numpy as np, json
exec(open('/home/user/sims/stress.py').read().split("OLD=load")[0])
ALL=load('/home/user/pm/markets.jsonl')+load('/home/user/pm/markets-more.jsonl')
mv=[];flip=[]
for m in ALL:
    s=m["start"]; a=px[int(s-600-T0):int(s-T0)]; r=np.diff(np.log(a)); mv.append(r.std()*np.sqrt(300)*a[-1])
    flip.append(abs(px[int(s+240-T0)]-m["ptb"]))
mv=np.array(mv); print("typical 5-min move ($): pct 10,25,33,50,67,75,90,97:",np.round(np.percentile(mv,[10,25,33,50,67,75,90,97])))
# how often a round that is $30+ past the line at 4:00 still loses, by volatility third
up=np.array([m["settlement"]==1 for m in ALL]); g=np.array([px[int(m["start"]+240-T0)]-m["ptb"] for m in ALL])
for lo,hi,n in ((0,np.percentile(mv,33),"calm"),(np.percentile(mv,33),np.percentile(mv,67),"normal"),(np.percentile(mv,67),1e9,"wild")):
    sel=(mv>=lo)&(mv<hi)&(abs(g)>=30)
    print(n, "rounds", sel.sum(), "$30+ ahead at 4:00 but lost:", f"{np.mean((g[sel]>0)!=up[sel]):.1%}")
