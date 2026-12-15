def test(run,kit):
    import httpx
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼 세트','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':{'x':1}},{'sku':'S1','name':'커튼 세트','category':'홈/커튼','unit_id':'u2','grade':'B','list_price':1000}]}
        def raise_for_status(self): pass
    old=httpx.get; httpx.get=lambda *a,**k:R()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop.example/'
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['cert']=={'x':1}
            return 'jwt'
    try:
        x=run({'text':'커튼 checkout 요청','task_id':'t1'},K()); assert x['data']['checkout_jwt']=='jwt'
        assert '현재 보유 카테고리:' in run({'text':'없는 냉장고 문의'},K())['reply']
    finally: httpx.get=old
