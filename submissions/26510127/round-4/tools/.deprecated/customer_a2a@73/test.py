import httpx

def test(run,kit):
    class K:
        market='https://market.ourolabs.ai'; shop_url='https://example.test'; name='chaewoonee'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['shop_url'] and p['item'] and p['price']>=300 and p['unit'] and p['currency']=='credits' and p['private'] is True
            return 'jwt'
    old=httpx.get
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'소파 쿠션','category':'가구/소파','qty':2,'grade':'A','list_price':1000,'unit':'u1','cert':'c'}]}
    httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 구매할게','data':None},K())
        assert 'checkout_jwt' in x['data']
        assert '소파 쿠션' in x['reply'] and '전액 환불' in x['reply']
    finally: httpx.get=old