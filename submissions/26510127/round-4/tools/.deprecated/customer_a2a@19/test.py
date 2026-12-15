def test(run, kit):
    import json
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'포근한 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':{'x':1}}]}
    calls=[]
    kit.market='https://market.ourolabs.ai'; kit.name='chaewoonee'; kit.shop_url='https://shop.example/'; kit.testing=True
    kit.token=lambda role:'tok'
    kit.sign_jwt=lambda p,role: (calls.append(p) or 'jwt')
    old=__import__('httpx').get; __import__('httpx').get=lambda *a,**k:R()
    try:
        out=run({'text':'소파 사고 결제할게'},kit)
        assert len(calls)==1
        p=calls[0]
        assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
        assert p['item']=='S1' and p['unit']=='u1' and p['shop_url']==kit.shop_url and p['price']==600
        assert out['data']['checkout_jwt']=='jwt'
        out2=run({'text':'없는 커튼'},kit)
        assert '가구/소파' in out2['reply']
    finally: __import__('httpx').get=old