def test(run, kit):
    import httpx
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'포근 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop/'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['price']==600 and p['warranty_hours']==72
            return 'jwt'
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        out=run({'text':'소파 결제할게'},K())
        assert out['data']['checkout_jwt']=='jwt'
        assert '전액 환불' in out['reply']
    finally: httpx.get=old