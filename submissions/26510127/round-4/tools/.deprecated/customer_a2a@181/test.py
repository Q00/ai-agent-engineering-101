def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'items':[{'sku':'S1','name':'소파 베드','category':'가구/소파','list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c'}]}]}
    import sys
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            return 'jwt'
    try:
        z=run({'text':'소파 결제','task_id':'t'},K())
        assert z['data']['checkout_jwt']=='jwt'
        assert '소파 베드' in z['reply']
    finally: httpx.get=old