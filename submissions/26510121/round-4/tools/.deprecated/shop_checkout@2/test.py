def test(run, kit):
    class K:
        testing=True; name='seochanit'; shop_url='https://shop.example/'
        def sign_jwt(self,p,r):
            assert p['item']=='G3314c8d9' and p['unit']=='u1' and p['currency']=='credits'
            assert p['claim']=='B'
            return 'jwt'
        def sign(self,p,r):
            assert set(p)=={'shop','item','price','task'}; return 'sig'
    out=run({'sku':'G3314c8d9','unit':'u1','price':2707,'task':'t1','claim':'B등급, 소비기한 2027-01-15까지'},K())
    assert out['checkout_jwt']=='jwt' and out['sig_seller']=='sig'
    assert out['payload']['claim']=='B'
    assert run({'sku':'bad','unit':'u1','price':1,'task':'t2','claim':'A'},K())['error']
