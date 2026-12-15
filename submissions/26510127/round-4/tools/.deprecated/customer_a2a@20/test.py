def test(run, kit):
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop.example'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert p['shop_url'] and p['item'] and p['unit'] and isinstance(p['price'],int)
            assert p['currency']=='credits' and p['private'] is True
            return 'jwt'
    import httpx
    old=httpx.get
    class R:
        def raise_for_status(self):pass
        def json(self):return {'inventory':[{'sku':'S1','name':'소파 쿠션','category':'가구/소파','qty':1,'grade':'A','list_price':1000,'units':[{'unit_id':'u1','grade':'A','cert':'C'}]}]}
    httpx.get=lambda *a,**k:R()
    out=run({'text':'소파 구매할게요'},K())
    assert out['data']['checkout_jwt']=='jwt'
    httpx.get=old