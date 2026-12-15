def test(run, kit):
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k: Resp()
    captured={}
    oldsign=kit.sign_jwt
    kit.sign_jwt=lambda p,r: (captured.update(p) or 'jwt')
    try:
        assert run({'text':'소파 사고 싶어요'},kit)['state']=='input_required'
        out=run({'text':'소파 결제할게요'},kit)
        assert out['state']=='completed' and out['data']['checkout_jwt']=='jwt'
        for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']: assert k in captured
        assert captured['item']=='S1' and captured['unit']=='u1' and captured['shop_url']
    finally:
        httpx.get=old; kit.sign_jwt=oldsign