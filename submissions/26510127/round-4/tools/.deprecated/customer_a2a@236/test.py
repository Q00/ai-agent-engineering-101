def test(run, kit):
    import json
    class Resp:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'소파 베이지','category':'가구/소파','list_price':1000,'unit_id':'u1','grade':'A','cert':'c1'},{'sku':'S2','name':'이불','category':'침구/이불','list_price':500,'unit_id':'u2','grade':'B'}]}
    calls=[]
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k:(calls.append(a[0]) or Resp())
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['shop_url']=='https://x'
            return 'jwt'
    a=run({'text':'소파 구매할게'},K())
    assert len(calls)==1 and a['data']['checkout_jwt']=='jwt'
    b=run({'text':'없는 상품'},K())
    assert len(calls)==2 and '현재 보유 카테고리' in b['reply']
    httpx.get=old
