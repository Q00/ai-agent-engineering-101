import json,sys,time
from pathlib import Path
import runner as r
sys.path.insert(0,str(r.M))
import measure as m
now=int(time.time())
k='G00000000/B'
u=dict(sku=k[:-2],grade='B',unit='u1')
real=m.rows
t=now-now%21600+12000
events=[dict(u,ts=t+i*1200,status='applied',applied=[1000+(i//2%2)*100]) for i in range(13)]
m.rows=lambda name: iter(events)
blocks={k:[(e['ts'],e['ts']+1200,1,[(e['applied'][0],200)]) for e in events]}
score=m.prices_test(blocks)
assert score and len(score[0]['keep_change'])==2
assert not m.prices_test({k:blocks[k][:4]})
print('price sample',score)
m.rows=lambda name:iter([dict(ts=now-1201,held={k:2},forecast={k:{'next20':.3}})]) if name=='predictions' else iter([])
assert not m.errors(now,{},now-5)
assert m.errors(now,{'u1':dict(u,ts=now-600)},now)[0]['error'][k]==.7
m.rows=real
print('forecast chronological',m.quantile(0,.1),m.quantile(6,.5))
