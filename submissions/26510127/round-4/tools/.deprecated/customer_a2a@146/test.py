def test(run,kit):
    import httpx
    class R:
        def raise_for_status(self): pass
        def json(self): return {'items':[{'sku':'S1','name':'포근 소파','category':'생활/소파','list_price':1000,'units':[{'unit':'u1','grade':'A','cert':'c1'}]}]}
    old=httpx.get; n=[0]
    def get(*a,**k): n[0]+=1; return R()
    httpx.get=get
    class K:
        market='https://market.ourolabs.ai'; name='chaewoonee'; shop_url='https://shop'; testing=True
        def token(self,r): return 'token'
        def sign_jwt(self,p,r):
            assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
            assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://shop'
            return 'jwt'
    try:
        o=run({'text':'소파 살게요'},K()); assert n[0]==1 and o['data']['checkout_jwt']=='jwt' and '전액 환불' in o['reply']
    finally: httpx.get=old