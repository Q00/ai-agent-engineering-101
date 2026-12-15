def test(run,kit):
    import logic
    class Resp:
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c1'}]}]}
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k: Resp()
    kit.market='https://market.ourolabs.ai'; kit.name='shop'; kit.shop_url='https://shop.example'
    kit.token=lambda role:'token'
    kit.sign_jwt=lambda payload,role:'jwt'
    try:
        result=run({'text':'소파 구매할게요'},kit)
        assert result['state']=='completed'
        assert result['data']['checkout_jwt']=='jwt'
    finally:
        logic.httpx.get=old