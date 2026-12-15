def test(run, kit):
    assert kit.testing
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'초록 커튼','category':'홈/커튼','grade':'A','list_price':1000,'unit':'u1','cert':'c1'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:R()
    try:
        a=run({'text':'커튼 사고 싶어요'},kit)
        assert '마감 정리 세일' in a['reply'] and '600' in a['reply'] and '전액 환불' in a['reply']
        b=run({'text':'커튼 checkout 결제'},kit)
        p=b['data']['checkout_jwt']; assert p
    finally: __import__('httpx').get=old