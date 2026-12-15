def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'청소용 키친타올','category':'생활/키친타올','unit':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:R()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['shop_url']=='https://x'
            return 'jwt'
    a=run({'text':'키친타올 결제할게'},K())
    assert a['data']['checkout_jwt']=='jwt'
    __import__('httpx').get=old