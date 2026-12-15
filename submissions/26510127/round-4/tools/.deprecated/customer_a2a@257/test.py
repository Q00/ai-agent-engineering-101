def test(run, kit):
    import httpx
    class K:
        market='https://market.ourolabs.ai'; name='testshop'; shop_url='https://example.test/'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['shop']=='testshop' and p['currency']=='credits' and p['private'] is True
            return 'jwt'
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'포근한 소파','category':'가구/소파','grade':'A','list_price':1000,'units':[{'unit_id':'u1','grade':'A','cert':'c1'}]}]}
    httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 구매할게요'},K()); assert x['data']['checkout_jwt']=='jwt'; assert '600 credits' in x['reply']
        y=run({'text':'없는 물건'},K()); assert '가구/소파' in y['reply']
    finally: httpx.get=old
