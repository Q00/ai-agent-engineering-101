def test(run,kit):
    import httpx,time
    old=httpx.get
    class R:
        def __init__(self,x): self.x=x
        def raise_for_status(self): pass
        def json(self): return self.x
    catalog=[{'sku':'A','name':'Apple'},{'sku':'B','name':'Bread'}]
    units=[{'unit':'1','sku':'A','kind':'food','expires_at':time.time()+1000},{'unit':'2','sku':'A','kind':'food','expires_at':time.time()-1}]
    def mock(url,**kw):
        if url.endswith('/api/catalog'): return R(catalog)
        assert kw['headers']['authorization'].startswith('Bearer ')
        return R({'units':units})
    try:
        httpx.get=mock
        assert run({'text':'Apple 주세요','data':{'quantity':1}},kit)['data']['items'][0]['available_units']==1
        assert run({'data':{'acceptable':['B','A'],'qty':1}},kit)['data']['items'][0]['sku']=='A'
        assert run({'data':{'sku':'A','quantity':2}},kit)['data']['items'][0]['available_units']==1
        assert run({'data':{'sku':'A'}},kit)['state']=='input_required'
        assert run({'data':[]},kit)['state']=='input_required'
        assert run({'data':{'sku':'missing','quantity':1}},kit)['state']=='input_required'
        units.append({'unit':'3','sku':'A','kind':'food','expires_at':None})
        assert '확인할 수 없습니다' in run({'data':{'sku':'A','quantity':1}},kit)['reply']
        units.pop()
        def failure(*a,**k): raise httpx.ConnectError('failure')
        httpx.get=failure
        assert '확인할 수 없습니다' in run({'data':{'sku':'A','quantity':1}},kit)['reply']
        def bad(url,**kw): return R(catalog if url.endswith('/api/catalog') else {'units':'bad'})
        httpx.get=bad
        assert '확인할 수 없습니다' in run({'data':{'sku':'A','quantity':1}},kit)['reply']
    finally: httpx.get=old
