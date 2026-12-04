def test(run,kit):
    import httpx
    old=httpx.get
    class R:
        def __init__(self,v): self.v=v
        def raise_for_status(self): pass
        def json(self): return self.v
    def get(url,**kw):
        if url.endswith('/ledger'): return R([{'kind':'settle','data':{'sku':'X'}}])
        if url.endswith('/catalog'): return R([{'sku':'X'}])
        return R({})
    httpx.get=get
    try:
        x=run({},kit); assert x['sale_count']==1 and x['recent_sales'][0]['catalog']['sku']=='X'
    finally: httpx.get=old
