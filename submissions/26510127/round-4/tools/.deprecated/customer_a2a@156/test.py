def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼 세트','category':'홈/커튼','list_price':1000,'units':[{'unit_id':'U1','grade':'A','cert':'CERT'}]}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:R()
    try:
        a=run({'text':'커튼 구매할게요'},kit)
        assert a['state']=='completed'
        p=a['data']['checkout_jwt']; assert p
        b=run({'text':'없는상품'},kit)
        assert '현재 재고 카테고리' in b['reply']
    finally: __import__('httpx').get=old