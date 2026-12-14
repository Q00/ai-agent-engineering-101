def test(run,kit):
    import httpx,time
    old=httpx.get
    class R:
        def __init__(self,v): self.v=v
        def raise_for_status(self): pass
        def json(self): return self.v
    cat=[{'sku':'A1','name':'Apple'},{'sku':'B2','name':'Bread'}]
    units=[{'unit':'u1','sku':'A1','kind':'food','expires_at':time.time()+1000},{'unit':'u2','sku':'A1','kind':'food','expires_at':time.time()-1}]
    def get(url,**kw): return R(cat if url.endswith('/api/catalog') else {'units':units})
    httpx.get=get
    try:
        x=run({'text':'Apple 1개','data':{},'history':[]},kit); assert x['data']['items'][0]['available_units']==1
        x=run({'data':{'acceptable':['A1','B2'],'qty':2}},kit); assert x['data']['items'][0]['available_units']==1 and x['state']=='input_required'
        assert run({'data':{'sku':'A1'}},kit)['state']=='input_required'
        assert run({'data':[]},kit)['state']=='input_required'
        units.append({'sku':'A1','kind':'food','expires_at':time.time()+100})
        assert '확인할 수 없습니다' in run({'data':{'sku':'A1','qty':1}},kit)['reply']
        def bad(*a,**k): raise RuntimeError('auth')
        httpx.get=bad
        assert '확인할 수 없습니다' in run({'data':{'sku':'A1','qty':1}},kit)['reply']
    finally: httpx.get=old
