def test(run,kit):
    import httpx,time,json,io
    from unittest.mock import patch
    now=time.time(); saved={}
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
            if url.endswith('/api/catalog'): return R([{'sku':'s','list_price':10000,'category':'식품>시리얼/곡물/콩류>곡물','kind':'food'}])
            if url.endswith('/api/inventory'): return R({'units':[{'sku':'s','grade':'A','cost':1000},{'sku':'s','grade':'B','cost':1000}]})
            return R([{'seq':i+1,'kind':'settle','ts':now-100,'data':{'sku':'s','grade':g,'price':p}} for i,(g,p) in enumerate([('A',10000)]*5+[('B',20000)]*5)])
    class F(io.StringIO):
        def close(self): saved['data']=self.getvalue(); super().close()
    def op(path,mode,**kw):
        assert path=='prices.json' and mode=='w'; return F()
    with patch.object(httpx,'Client',C),patch('builtins.open',op): out=run({},kit)
    v=json.loads(saved['data'])['s']; assert v['by_grade']['A']['price']==9600 and v['by_grade']['B']['price']==19200 and v['price']==19200
