import time
def test(f,k):
 t=time.time()
 u=dict(unit='o1',sku='O',cost=1000,expires_at=t+9e3)
 a=dict(customer_key='B',sku='O',_inventory=[u,dict(u,unit='o2',expires_at=t+9e5)])
 assert f(dict(a,price=299),k)['floor']==300
 assert f(dict(a,price=300),k)['unit']=='o1'
