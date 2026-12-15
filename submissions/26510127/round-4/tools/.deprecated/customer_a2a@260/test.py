def test(run,kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','product_name':'포근 소파','category':'가구/소파','unit':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    class H:
        def get(self,*a,**k): return R()
    import sys; sys.modules['httpx']=H()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://shop'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r): return 'jwt'
    o=run({'text':'소파 구매할게요'},K()); assert o['data']['checkout_jwt']=='jwt' and o['state']=='completed'
    o=run({'text':'안녕하세요'},K()); assert '마감 정리 세일' in o['reply']