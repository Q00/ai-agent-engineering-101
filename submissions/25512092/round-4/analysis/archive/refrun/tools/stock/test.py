def test(f,k):
 u=dict(unit='s3',sku='S',name='라면',grade='A',cost=1000,list_price=3000)
 v=dict(u,unit='s4',grade='B',cost=2000)
 r=f(dict(_inventory=[u,v]),k)['stock']
 assert '|A|1|2435|3000|2557' in r
 assert '|B|1|2435|3000|2557' in r
