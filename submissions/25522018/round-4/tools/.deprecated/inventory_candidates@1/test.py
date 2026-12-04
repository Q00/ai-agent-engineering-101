def test(run,kit):
    import httpx
    old=httpx.get
    class R:
        def __init__(self,v): self.v=v
        def raise_for_status(self): pass
        def json(self): return self.v
    def get(url,**kw):
        if url.endswith('catalog'): return R([{'name':'치약','sku':'a','category':'c'}])
        if url.endswith('demand'): return R([{'category':'c','median_price':10}])
        return R({})
    httpx.get=get
    try:
        x=run({},kit); assert x['items'][0]['sku']=='a' and x['demand'][0]['median_price']==10
    finally: httpx.get=old
