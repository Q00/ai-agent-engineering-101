def test(run, kit):
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'커튼 세트','category':'홈/커튼','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        a=run({'text':'커튼 결제할게요'},kit)
        assert a['state']=='completed'
        assert 'checkout_jwt' in a['data']
        b=run({'text':'없는 소파'},kit)
        assert b['state']=='completed' and '커튼' in b['reply']
    finally: httpx.get=old