import time
def test(f,k):
 n=time.time(); I=lambda s,t=1,e=0:dict(sku=s,target=t,est_cost=e); b=dict(_inventory=[],_reserved={}); r=f(dict(items=[I('T1',3,1000)],max_spend=3500,_inventory=[],_reserved={},_price={'T1':1000}),k); assert r['ok']