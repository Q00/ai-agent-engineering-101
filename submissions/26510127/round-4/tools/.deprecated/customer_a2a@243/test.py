def test(run,kit):
    assert callable(run)
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://example.test/'
        def token(self,r): return 'x'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['shop_url'] and p['item'] and p['price']>=300 and p['unit'] and p['currency']=='credits' and p['private'] is True
            return 'jwt'
    import httpx
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 이불','category':'침구','list_price':1000,'units':[{'id':'u1','grade':'A','cert':{'x':1}},{'id':'u2','grade':'B'}]}]}
    httpx.get=lambda *a,**k:R()
    try:
        z=run({'text':'이불 구매할게요'},K())
        assert z['data']['checkout_jwt']=='jwt'
        assert '마감 정리 세일' in z['reply'] and '전액 환불' in z['reply']
    finally: httpx.get=old