def test(run, kit):
    class K:
        market='https://market.ourolabs.ai'; name='test'; shop_url='https://test'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item'] and isinstance(p['price'],int) and p['unit'] and p['shop_url']
            return 'jwt'
    x=run({'text':'없는상품'},K())
    assert 'reply' in x