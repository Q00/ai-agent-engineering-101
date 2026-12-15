def test(run, kit):
    import json
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','grade':'A','unit':'u1','cert':'c1','list_price':1000},{'sku':'S2','name':'커튼','category':'홈/커튼','grade':'B','unit':'u2','list_price':800}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            return 'jwt'
    a=run({'text':'소파 결제할게요','task_id':'t1'},K())
    assert a['data']['checkout_jwt']=='jwt' and '소파' in a['reply']
    b=run({'text':'없는 상품'},K())
    assert '카테고리' in b['reply']
    __import__('httpx').get=old
