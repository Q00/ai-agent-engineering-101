def test(run,kit):
    import json,io,httpx
    from unittest.mock import patch
    data={}; units=[{'sku':'a','name':'냉장고','kind':'goods'},{'sku':'f','name':'수납장','kind':'goods'}]
    class R:
        def __init__(self,v): self.v=v
        def raise_for_status(self): pass
        def json(self): return self.v
    def get(url,**kw):
        assert url in ('https://market.ourolabs.ai/api/inventory','https://market.ourolabs.ai/api/catalog')
        return R({'units':units} if url.endswith('inventory') else [{'sku':'a','category':'가전'},{'sku':'f','category':'가구'}])
    class F(io.StringIO):
        def close(self): data['card']=json.loads(self.getvalue()); super().close()
    def op(p,m,**kw): assert p=='card.json' and m=='w'; return F()
    with patch.object(httpx,'get',get),patch('builtins.open',op):
        run({},kit); assert isinstance(data['card']['capabilities'],dict) and '가전 재고: 냉장고' in data['card']['description'] and '수납장' not in data['card']['description']; units.pop(0); run({},kit); assert '가전 재고:' not in data['card']['description']
