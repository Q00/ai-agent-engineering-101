def test(run,kit):
    import json
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 커튼','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'c1'},{'sku':'S2','product_name':'토퍼','category':'침구/토퍼','unit_id':'u2','grade':'B','list_price':500}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://shop'
            return 'jwt'
    try:
        x=run({'text':'커튼 구매할게요'},K()); assert x['data']['checkout_jwt']=='jwt'; assert '전액 환불' in x['reply']
        y=run({'text':'없는 소파'},K()); assert '현재 보유 카테고리' in y['reply']
    finally: httpx.get=old
