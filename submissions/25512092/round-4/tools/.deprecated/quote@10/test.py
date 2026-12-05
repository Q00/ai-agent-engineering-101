def test(f,k):
 import time
 v=dict(unit='q1',sku='Q',name='사과 2kg',grade='A',cost=1000,list_price=3000)
 r=f(dict(customer_key='D',query='사과',_inventory=[v]),k)
 assert r['ok'] and r['price']>0 and '바로 결제서' in r['say']