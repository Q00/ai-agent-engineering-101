def test(run,kit):
    import sys
    class Resp:
        def raise_for_status(self):pass
        def json(self):return {'inventory':[{'sku':'S1','name':'겨울 커튼','category':'홈/커튼','unit':'u1','grade':'A','price':1000,'cert':'c1'}]}
    class H:
        def get(self,*a,**k):return Resp()
    old=sys.modules.get('httpx');sys.modules['httpx']=H()
    class K:
        market='https://market.ourolabs.ai';name='x';shop_url='https://x/'
        def token(self,r):return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1';return 'jwt'
    assert run({'text':'커튼 구매할게','task_id':'t1'},K())['data']['checkout_jwt']=='jwt'
    assert '현재 보유 카테고리:' in run({'text':'없는 상품'},K())['reply']
    if old is not None:sys.modules['httpx']=old