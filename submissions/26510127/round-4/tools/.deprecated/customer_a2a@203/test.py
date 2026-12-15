def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼 세트','category':'생활/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['price']==600
            return 'jwt'
    try:
        a=run({'text':'커튼 구매할게요'},K())
        assert a['data']['checkout_jwt']=='jwt'
        assert '전액 환불' in a['reply'] and '마감 정리 세일' in a['reply']
        b=run({'text':'없는상품'},K())
        assert '현재 보유 카테고리' in b['reply']
    finally: httpx.get=old