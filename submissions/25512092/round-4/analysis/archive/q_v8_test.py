import time
def test(f,k):
 v=dict(unit='q1',sku='Q',name='사과 2kg',grade='A',cost=1000,list_price=3000);u=dict(v,unit='q2',grade='C',expires_at=time.time()+9e3);assert f(dict(customer_key='D',query='사과',_inventory=[v,u]),k)['ok']