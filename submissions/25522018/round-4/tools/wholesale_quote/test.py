def test(run,kit):
    import httpx
    og,op=httpx.get,httpx.post
    calls=[]
    class R:
        def __init__(self,s,b): self.status_code=s; self.b=b
        def json(self): return self.b
    try:
        httpx.get=lambda *a,**k:R(200,{'open':True,'now':1,'closes_at':10})
        def post(url,**kw):
            calls.append((url,kw)); return R(402,{'quote':'q','total':50,'units':[{'grade':'A'}]})
        httpx.post=post
        x=run({'sku':'X','qty':1},kit)
        assert x['status']=='quote_only' and not x['owned'] and not x['paid']
        assert calls[0][1]['json']=={'sku':'X','qty':1} and len(calls)==1
        assert 'error' in run({'sku':'X','qty':True},kit) and len(calls)==1
        httpx.get=lambda *a,**k:R(200,{'open':False})
        assert 'error' in run({'sku':'X','qty':1},kit) and len(calls)==1
        httpx.get=lambda *a,**k:R(200,{'open':True})
        httpx.post=lambda *a,**k:R(429,{'wait':10})
        assert run({'sku':'X','qty':1},kit)['http_status']==429
        httpx.post=lambda *a,**k:R(402,{'bad':1})
        assert 'error' in run({'sku':'X','qty':1},kit)
        def fail(*a,**k): raise RuntimeError('offline')
        httpx.get=fail
        assert 'error' in run({'sku':'X','qty':1},kit)
    finally: httpx.get,httpx.post=og,op
