def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 커튼','category':'홈/침구/커튼','list_price':1000,'unit_id':'u1','grade':'A','cert':'C1'},{'sku':'S1','name':'고급 커튼','category':'홈/침구/커튼','list_price':1000,'unit_id':'u2','grade':'B'}]}
    import logic
    old=logic.httpx.get; logic.httpx.get=lambda *a,**k:Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://x'
            return 'jwt'
    a=run({'text':'커튼 사고 싶어요'},K()); assert 'checkout_jwt' in a['data']
    b=run({'text':'없는 냉장고'},K()); assert '현재 보유 카테고리' in b['reply']
    logic.httpx.get=old