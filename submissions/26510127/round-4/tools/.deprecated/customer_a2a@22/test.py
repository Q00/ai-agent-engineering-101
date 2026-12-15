def test(run,kit):
    import logic
    class R:
        def json(self): return {'inventory':[{'sku':'T1','name':'테스트 커튼','category':'홈>커튼','list_price':1000,'grade':'A','unit':'U1','cert':{'x':1}}]}
    old=logic.httpx.get; logic.httpx.get=lambda *a,**k:R()
    class K:
        market='https://market.ourolabs.ai'; name='shop'; shop_url='https://shop'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='T1' and p['unit']=='U1' and p['price']==600
            return 'jwt'
    try:
        x=run({'text':'커튼 구매할게요'},K())
        assert x['data']['checkout_jwt']=='jwt'
    finally: logic.httpx.get=old