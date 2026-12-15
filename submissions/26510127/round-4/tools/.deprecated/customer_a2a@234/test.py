def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'포근한 이불','category':'침구/이불','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'},{'sku':'S2','product_name':'소파','category':'가구/소파','grade':'B','list_price':2000,'unit_id':'u2'}]}
    import logic
    logic.httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://x'
            return 'jwt'
    a=run({'text':'이불 구매할게'},K())
    assert a['data']['checkout_jwt']=='jwt'
    b=run({'text':'없는 상품'},K())
    assert '현재 보유 카테고리' in b['reply']
