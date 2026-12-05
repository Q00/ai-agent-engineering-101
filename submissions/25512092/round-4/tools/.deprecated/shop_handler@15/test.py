import json
def test(f,k):
 u=dict(unit='h1',sku='H',cost=9); v=dict(u,unit='h2',expires_at=9e11)
 json.dump({'offers':{'C':{'sku':'H','price':300,'ts':9e9,'unit':'h1'}}},open('test_state.json','w'))
 f(dict(claimed_from='C',text='살게',_inventory=[u,v]),k)
 assert 'h1' in open('test_state.json').read()