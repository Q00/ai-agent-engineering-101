def test(run, kit):
    import json
    assert callable(run)
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://example.test/' ; testing=True
        def token(self,r): return 'x'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['shop']=='chaewoonee' and p['currency']=='credits' and p['private'] is True
            assert p['price']>=300 and p['unit']
            return 'jwt'
    old=None
    import httpx
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','units':[{'unit_id':'u1','grade':'A','cert':'c1'}],'list_price':1000}]}
    old=httpx.get; httpx.get=lambda *a,**k: Resp()
    try:
        out=run({'text':'소파 결제할게요'},K())
        assert out['data']['checkout_jwt']=='jwt'
        assert '소파' in out['reply'] and '전액 환불' in out['reply']
        out2=run({'text':'없는 상품'},K())
        assert '가구/소파' in out2['reply']
    finally: httpx.get=old
