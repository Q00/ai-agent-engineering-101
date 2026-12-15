import json
class R:
    def raise_for_status(self): pass
    def json(self): return {'inventory':[{'sku':'S1','product_name':'겨울 커튼','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
class H:
    def get(self,*a,**k): return R()
def test(run,kit):
    import logic
    old=logic.httpx.get; logic.httpx.get=H().get
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://shop';
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['unit']=='u1' and p['shop_url']=='https://shop' and p['price']==600
            return 'jwt'
    a=run({'text':'커튼 결제할게요'},K())
    assert a['data']['checkout_jwt']=='jwt'
    assert '전액 환불' in a['reply'] and '마감' in a['reply']
    logic.httpx.get=old
