def test(run,kit):
    import httpx,time
    old=httpx.get
    class R:
        def __init__(self,x): self.x=x
        def raise_for_status(self): pass
        def json(self): return self.x
    catalog=[{'sku':'A','name':'Apple'},{'sku':'B','name':'Bread'}]
    units=[{'sku':'A','expires_at':time.time()+1000},{'sku':'A','expires_at':time.time()-1}]
    def mock(url,**kw):
        if url.endswith('/api/catalog'): return R(catalog)
        assert kw['headers']['authorization'].startswith('Bearer ')
        return R({'units':units})
    try:
        httpx.get=mock
        r=run({'text':'Apple 주세요','data':{'quantity':1}},kit); assert r['data']['items'][0]['available_units']==1
        r=run({'data':{'acceptable':['B','A'],'qty':1}},kit); assert r['data']['items'][0]['sku']=='A'
        r=run({'data':{'sku':'A','quantity':2}},kit); assert r['state']=='input_required' and r['data']['items'][0]['available_units']==1
        assert run({'data':{'sku':'A'}},kit)['state']=='input_required'
        assert run({'data':[]},kit)['state']=='input_required'
        assert run({'data':{'sku':'Z','qty':1}},kit)['state']=='input_required'
        httpx.get=lambda url,**kw: R(catalog if url.endswith('/api/catalog') else {'units':[{'sku':'A'}]})
        assert '확인할 수 없습니다' in run({'data':{'sku':'A','qty':1}},kit)['reply']
        def fail(*a,**k): raise RuntimeError('auth failed')
        httpx.get=fail
        assert '확인할 수 없습니다' in run({'data':{'sku':'A','qty':1}},kit)['reply']
    finally: httpx.get=old
