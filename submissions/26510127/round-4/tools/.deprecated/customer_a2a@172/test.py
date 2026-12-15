def test(run, kit):
    class Resp:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'파란 소파','category':'가구/소파','list_price':1000,'unit_id':'u1','grade':'A','cert':'C1'},{'sku':'S1','name':'파란 소파','category':'가구/소파','list_price':1000,'unit_id':'u2','grade':'B'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:Resp()
    class K:
        market='https://market.ourolabs.ai'; shop_url='https://shop.test'; name='chaewoonee'; testing=True
        def token(self,r): return 't'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit'] in ('u1','u2')
            return 'jwt'
    try:
        x=run({'text':'소파 구매할게요','task_id':'t1'},K())
        assert x['data']['checkout_jwt']=='jwt'
        assert '전액 환불' in x['reply']
    finally: __import__('httpx').get=old