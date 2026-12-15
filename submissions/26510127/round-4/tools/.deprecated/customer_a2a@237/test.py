def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'폭신 소파','category':'가구>소파','unit':'u1','grade':'A','list_price':1000,'cert':'c1'},{'sku':'S2','product_name':'고춧가루','category':'식품>조미료','unit':'u2','grade':'B','list_price':800}]}
    import logic
    old=logic.httpx.get; logic.httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://shop'
            return 'jwt'
    a=run({'text':'소파 구매할게요'},K()); assert a['data']['checkout_jwt']=='jwt'; assert '전액 환불' in a['reply']
    b=run({'text':'없는 상품'},K()); assert '소파' in b['reply'] or '조미료' in b['reply']
    logic.httpx.get=old
