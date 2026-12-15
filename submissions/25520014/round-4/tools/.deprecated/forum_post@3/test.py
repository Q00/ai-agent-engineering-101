def test(run,kit):
    import httpx,io,json
    from unittest.mock import patch
    files={'prices.json':json.dumps({'a':{'price':100,'grain':False,'market_median':200},'g':{'price':300,'grain':True}})}; sent=[]
    class F(io.StringIO):
        def __init__(self,p,m): self.p=p; self.m=m; super().__init__(files.get(p,''))
        def close(self):
            if self.m=='w': files[self.p]=self.getvalue()
            super().close()
    def op(p,m='r',**kw):
        assert p in ('prices.json','forum_state.json')
        if m=='r' and p not in files: raise FileNotFoundError(p)
        return F(p,m)
    class R:
        status_code=200
        def raise_for_status(self): pass
        def json(self): return {'units':[{'sku':'a','name':'냉장고','kind':'goods'},{'sku':'g','name':'쌀','kind':'food'}]}
    def get(url,**kw): assert url=='https://market.ourolabs.ai/api/inventory'; return R()
    def post(url,**kw): assert url=='https://market.ourolabs.ai/api/forum'; sent.append(kw['json']['text']); return R()
    with patch('builtins.open',op),patch.object(httpx,'get',get),patch.object(httpx,'post',post):
        out=run({},kit); assert out['posted'] and sent[0].splitlines()[1]=='가전 재고 정리' and '냉장고 100원, 시장가 200원' in sent[0]; assert run({},kit)['skipped']=='interval'
