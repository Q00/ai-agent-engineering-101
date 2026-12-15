def test(run,kit):
    import httpx,time,json,io,math
    from unittest.mock import patch
    now=time.time(); files={}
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
            if url.endswith('/api/catalog'): return R([{'sku':'g','list_price':10000,'category':'식품>시리얼/곡물/콩류>곡물','kind':'food'},{'sku':'a','list_price':20000,'category':'가전','kind':'goods'},{'sku':'f','list_price':20000,'category':'가구','kind':'goods'}])
            if url.endswith('/api/inventory'): return R({'units':[{'sku':'g','grade':'A','cost':1000},{'sku':'g','grade':'B','cost':1000},{'sku':'a','grade':'A','cost':20000,'name':'x'},{'sku':'a','grade':'A','cost':10000,'name':'y'},{'sku':'f','grade':'A','cost':10000}]})
            return R([{'seq':i+1,'kind':'settle','ts':now-100,'data':{'sku':'g','grade':g,'price':p}} for i,(g,p) in enumerate([('A',10000)]*5+[('B',20000)]*5)])
    class F(io.StringIO):
        def __init__(self,path,mode): self.path=path; self.mode=mode; super().__init__(files.get(path,''))
        def close(self):
            if self.mode=='w': files[self.path]=self.getvalue()
            super().close()
    def op(path,mode='r',**kw):
        assert path in ('prices.json','appliance_start.json')
        if mode=='r' and path not in files: raise FileNotFoundError(path)
        return F(path,mode)
    with patch.object(httpx,'Client',C),patch('builtins.open',op):
        r=run({},kit); assert 'g' in r['grain_debug']; assert len(r['appliance_debug']['a'])==2
        v=json.loads(files['prices.json'])
        assert v['g']['by_grade']['A']['price']==9600 and v['g']['by_grade']['B']['price']==19200
        assert v['a']['price']==math.ceil((10000*1.03+210)/.99); assert len(v['a']['units'])==2; assert v['f']['price']==12600
        start=json.loads(files['appliance_start.json'])['start']; files['appliance_start.json']=json.dumps({'start':start-90000}); run({},kit)
        v=json.loads(files['prices.json']); assert v['a']['price']==math.ceil((10000+210)/.99)
