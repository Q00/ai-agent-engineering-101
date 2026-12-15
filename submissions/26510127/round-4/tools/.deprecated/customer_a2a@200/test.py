def test(run, kit):
    class K:
        market='https://market.ourolabs.ai'; name='testshop'; shop_url='https://example.test'; testing=True
        def sign_jwt(self,p,r):
            assert p['item']=='TESTSOFA' and p['price']==600 and p['unit']=='u1' and p['shop_url']==self.shop_url
            return 'jwt'
    x=run({'text':'소파 구매할게요'}, K())
    assert x['state']=='completed' and x['data']['checkout_jwt']=='jwt'
