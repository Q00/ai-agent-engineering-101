import json

def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'폭신 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':{'ok':1}},{'sku':'S2','name':'이불','category':'침구','unit_id':'u2','grade':'B','list_price':800}]}
    import logic
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k: Resp()
    class K:
        market='https://market.ourolabs.ai'; shop_url='https://shop.example'; name='chaewoonee'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']==self.shop_url
            return 'jwt'
    try:
        out=run({'text':'소파 구매할게요','data':None,'claimed_from':'x','task_id':'t','context_id':'c','history':[]},K())
        assert out['data']['checkout_jwt']=='jwt'
        assert '전액 환불' in out['reply']
        out=run({'text':'없는 물건','data':None},K())
        assert '가구/소파' in out['reply']
    finally: logic.httpx.get=old