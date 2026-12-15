def test(run, kit):
    import json
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'파란 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1','quantity':1}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 살게요'},kit)
        assert x['state']=='completed' and 'checkout_jwt' in x['data']
        assert x['data']['checkout_jwt']
        y=run({'text':'없는 물건'},kit)
        assert '보유 카테고리' in y['reply']
    finally: httpx.get=old