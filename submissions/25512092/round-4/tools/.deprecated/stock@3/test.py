def test(f,k):
 u=dict(unit='s3',sku='S',name='야채',grade='A',cost=1000,list_price=3000)
 v=dict(u,unit='s4',sku='R',name='라면',grade='B')
 r=f(dict(_inventory=[u,v]),k)['stock']
 assert '|A|1|1324|3000|2400' in r
 assert '|B|1|1324|3000|1390' in r