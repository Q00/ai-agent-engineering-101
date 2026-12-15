import httpx

def test(run,kit):
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['private'] is True and p['currency']=='credits' and p['price']>=300
            return 'jwt'
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'빨간 소파','category':'가구/소파','list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c1'}]}]}
    httpx.get=lambda *a,**k:R()
    try:
        assert '소파' in run({'text':'소파 사고 싶어요'},K())['reply']
        assert run({'text':'소파 결제할게요'},K())['data']['checkout_jwt']=='jwt'
        assert '현재 보유 카테고리' in run({'text':'없는 과자'},K())['reply']
    finally: httpx.get=old