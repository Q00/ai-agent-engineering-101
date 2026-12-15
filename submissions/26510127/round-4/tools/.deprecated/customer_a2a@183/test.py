import json
class R:
    def json(self):
        return {'inventory':[{'sku':'S1','product_name':'겨울 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
class H:
    def get(self,*a,**k): return R()
def test(run,kit):
    old=__import__('httpx').get
    __import__('httpx').get=H().get
    class K:
        market='https://market.ourolabs.ai'; name='x'; shop_url='https://x'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://x'
            return 'jwt'
    out=run({'text':'소파 checkout'},K())
    assert out['data']['checkout_jwt']=='jwt'
    assert '전액 환불' in out['reply']
    __import__('httpx').get=old
