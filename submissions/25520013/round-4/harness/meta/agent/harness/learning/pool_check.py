import runner_pool as r
import json,sys
sys.path.insert(0,str(r.M))
import measure_pool as m
a=r.run()
f=a['info']['forecast']
for k in ('G08f8a849/B','G0746760c/B'):
    print(k,f[k])
    b=f[k]['basis2']
    assert 0<=f[k]['low']<=f[k]['mid'] and f[k]['n']==b['sold72']
    assert b['hours72']<=72 and b['sold72']>1 and b['market24']>0 and f[k]['mid']>3
assert all(0<=v['low']<=v['mid'] for v in f.values())
t=a['info']['ts']
sku='G00000000'
k=sku+'/B'
u=dict(sku=sku,grade='B',unit='x')
m.read=lambda name,default:dict(as_of=t,market_shares=[dict(u,market_units=100,own_units=8)]) if name=='market' else dict(requests=[dict(ts=t-1,sku=sku,grade=None,customer='customer')])
m.rows=lambda name:iter([])
spans=[(t-3600,t-3590,k,'x',1,False)]
orders={'x':dict(u,amount=1,ts=t-3590)}
v=m.model(t,spans,orders,{'x':u},{k:0})[0][k]
print('sparse',v)
assert v['n']==1 and v['basis2']['unmet6']==1 and v['mid']>3
assert v['hours']==0
print('pooled sparse case passed')
