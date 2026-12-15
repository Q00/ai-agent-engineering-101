def test(run, kit):
    class R:
        def json(self): return {'items':[{'sku':'S1','name':'포근한 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c'}]}
    import logic
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 구매할게요'},kit)
        assert x['state']=='completed'
        assert 'checkout_jwt' in x['data']
        assert '마감 정리 세일' in x['reply']
    finally: logic.httpx.get=old