def test(run,kit):
    import httpx
    old=httpx.get
    class R:
        def __init__(self,v): self.v=v
        def raise_for_status(self): pass
        def json(self): return self.v
    def get(url,**kw):
        if url.endswith('/ledger'): return R([{'kind':'settle','data':{'item':'X'}}])
        if url.endswith('/catalog'): return R([{'sku':'X'}])
        return R({})
    httpx.get=get
    try:
        x=run({},kit); assert x['counts']['settle']==1 and x['samples']['settle'][0]['data']['item']=='X' and x['catalog'][0]['sku']=='X'
    finally: httpx.get=old
