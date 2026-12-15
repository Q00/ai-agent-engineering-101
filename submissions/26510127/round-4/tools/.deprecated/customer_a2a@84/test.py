def test(run, kit):
    import json
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {'inventory':[{'sku':'S1','product_name':'겨울 소파','category':'가구/소파','unit_id':'u1','grade':'A','price':1000,'cert':'c1'},{'sku':'S2','product_name':'이불 세트','category':'침구/이불','unit_id':'u2','grade':'B','price':500,'cert':'c2'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://example/'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']
            return 'jwt'
    try:
        a=run({'text':'소파 checkout'},K())
        assert a['data']['checkout_jwt']=='jwt'
        b=run({'text':'없는 상품'},K())
        assert '현재 보유 카테고리:' in b['reply']
    finally:
        httpx.get=old