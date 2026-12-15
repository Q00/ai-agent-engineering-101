import os,json

def test(run,kit):
    for p in ('supply_intent.json','supply_intent.json.tmp'):
        try: os.remove(p)
        except FileNotFoundError: pass
    class R:
        def __init__(self,status,data): self.status_code=status; self._d=data
        def json(self): return self._d
    calls=[]; paid=[]
    q={'quote':'Q-MOCK-1','total':2569,'pay':{'wei':2569*10**15,'to':'0x'+'1'*40,'data':'0x12'},'units':[{'sku':'SKU-MOCK-1'}]}
    def fake_get(url,**kw):
        if url.endswith('/api/chain.credit_wei'): return R(200,{'credit_wei':10**15})
        if url.endswith('/api/inventory'): return R(200,{'units':[{'sku':'SKU-MOCK-1','unit':'U1'}]})
        raise AssertionError(url)
    def fake_post(url,**kw):
        calls.append((url,kw))
        if len([x for x in calls if x[0].endswith('/api/supply')])==1: return R(402,q)
        assert kw['json']['quote']=='Q-MOCK-1'
        return R(200,{'unit':'U1','quote':'Q-MOCK-1'})
    oldg,oldp=__import__('httpx').get,__import__('httpx').post
    __import__('httpx').get=fake_get; __import__('httpx').post=fake_post
    oldpay=kit.pay; kit.pay=lambda *a,**k: (paid.append(a) or '0x'+'a'*64)
    try:
        a=run({'sku':'SKU-MOCK-1','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20,'go':True},kit); assert a['state']=='SETTLED' and len(paid)==1
        assert calls[-1][1]['json']['quote']=='Q-MOCK-1'
        b=run({'sku':'SKU-MOCK-1','execute':True,'mandate_id':'sales-one-unit-20261124-v1','max_tokrw':20,'go':True},kit); assert b['reason']=='already_reserved' and len(paid)==1
    finally: __import__('httpx').get=oldg; __import__('httpx').post=oldp; kit.pay=oldpay
    for p in ('supply_intent.json','supply_intent.json.tmp'):
        try: os.remove(p)
        except FileNotFoundError: pass
