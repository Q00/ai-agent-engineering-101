def test(run, kit):
    import httpx
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'items':[{'sku':'S1','name':'커튼','category':'홈/커튼','list_price':1000,'grade':'A','units':[{'id':'u1','grade':'A','cert':'C1','status':'in_stock'}]}]}
    old = httpx.get
    httpx.get = lambda *a, **k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='shop'; shop_url='https://shop.example'; testing=True
        def token(self, r): return 't'
        def sign_jwt(self, p, r):
            assert set(p) == {'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['cert']=='C1'
            return 'jwt'
    try:
        out = run({'text':'커튼 결제할게요'}, K())
        assert out['data']['checkout_jwt'] == 'jwt'
        assert '마감 정리 세일' in out['reply']
    finally:
        httpx.get = old
