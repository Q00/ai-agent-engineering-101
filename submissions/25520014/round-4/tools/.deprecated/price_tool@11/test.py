def test(run,kit):
    import time,math
    from unittest.mock import patch
    now=1796218800+43200
    class R:
        def __init__(self,x): self.x=x
        def raise_for_status(self): pass
        def json(self): return self.x
    class C:
        def __init__(self,**kw): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def get(self,url,params=None):
            assert url.startswith('https://market.ourolabs.ai/')
            if url.endswith('/api/catalog'): return R([{'sku':'g','list_price':10000,'category':'식품>시리얼/곡물/콩류>곡물'},{'sku':'a','list_price':20000,'category':'가전'}])
            if url.endswith('/api/inventory'): return R({'units':[{'sku':'g','grade':'A','cost':1000},{'sku':'g','grade':'B','cost':1000},{'sku':'a','grade':'A','cost':10000}]})
            return R([{'seq':1,'kind':'settle','ts':now-100,'data':{'sku':'g','grade':'A','price':10000}},{'seq':2,'kind':'settle','ts':now-200,'data':{'sku':'g','grade':'A','price':9000}}])
    with patch('httpx.Client',C),patch('time.time',return_value=now):
        r=run({'dry_run':True},kit)
    assert r['grain_debug']['g'][0]['price']==8900
    assert r['grain_debug']['g'][1]['price']==8900
    assert r['appliance_debug']['a'][0]['price']==math.ceil((9000+210)/.99)
    assert r['appliance_start']==1796218800
