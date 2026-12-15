def test(run,kit):
    class H:
        def get(self,*a,**k):
            class R:
                def json(self): return {'inventory':[{'sku':'S1','name':'커튼','category':'홈/커튼','qty':1,'list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c'}]}]}
            return R()
    import types
    old=__import__('httpx').get; __import__('httpx').get=H().get
    try:
        r=run({'text':'커튼 구매할게요'},kit)
        assert 'checkout_jwt' in r['data']
        assert r['reply'] and '전액 환불' in r['reply']
    finally: __import__('httpx').get=old
