import time
def test(f,k):
 t=time.time()
 u=dict(unit='s5',sku='S',name='라면',grade='A',cost=1000,list_price=3000,expires_at=t+9e3)
 v=dict(u,unit='s6',expires_at=t+9e5)
 r=f(dict(_inventory=[u,v]),k)['stock'].split('\n')
 assert r[1]=='S|라면|A|1|2.5|300'
 assert 'S|라면|A|1|1324|3000|1390' in r
