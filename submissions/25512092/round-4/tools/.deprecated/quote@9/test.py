import time
def test(f,k):
 v=dict(unit='q1',sku='Q',name='사과 2kg',grade='A',cost=1000,list_price=3000,expires_at=time.time()+9e4)
 r=f(dict(customer_key='D',query='사과',_inventory=[v]),k)
 assert r['ok'] and r['grade']=='A'