def test(run,kit):
    import json,io,httpx
    from unittest.mock import patch
    data={}; units=[{'name':'냉장고','kind':'goods'}]
    class R:
        def raise_for_status(self): pass
        def json(self): return {'units':units}
    def get(url,**kw): assert url=='https://market.ourolabs.ai/api/inventory'; return R()
    class F(io.StringIO):
        def close(self): data['card']=json.loads(self.getvalue()); super().close()
    def op(p,m,**kw): assert p=='card.json' and m=='w'; return F()
    with patch.object(httpx,'get',get),patch('builtins.open',op):
        run({},kit); assert isinstance(data['card']['capabilities'],dict) and '가전 재고: 냉장고' in data['card']['description']; units.clear(); run({},kit); assert '가전 재고:' not in data['card']['description']
