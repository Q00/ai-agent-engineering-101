import json,time
def test(f,k):
 u=dict(unit='h1',sku='H',cost=9)
 v=dict(u,unit='h2',expires_at=time.time()+9e3)
 s='test_state.json'
 json.dump({'offers':{'C':{'sku':'H','price':300,'ts':9e9}}},open(s,'w'))
 f(dict(claimed_from='C',text='살게',_inventory=[u,v]),k)
 assert 'h2' in open(s).read()
