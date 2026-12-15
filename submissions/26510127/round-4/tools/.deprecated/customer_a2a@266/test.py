def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 이불','category':'침구','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
    import logic
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['price']==600
            return 'jwt'
    a=run({'text':'이불 구매할게요'},K())
    assert a['data']['checkout_jwt']=='jwt'
    assert '전액 환불' in a['reply']
    logic.httpx.get=old