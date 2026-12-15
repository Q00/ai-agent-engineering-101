def test(run, kit):
    import json
    calls=[]
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':'c1'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: (calls.append((a,k)) or Resp())
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x/'
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['price']==600 and p['private'] is True
            return 'jwt'
    try:
        out=run({'text':'소파 살게요'},K())
        assert len(calls)==1
        assert out['data']['checkout_jwt']=='jwt'
        assert '마감 정리 세일' in out['reply']
    finally: httpx.get=old