def test(run,kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','product_name':'푸른 소파','category':'가구/소파','list_price':1000,'units':[{'unit_id':'u1','grade':'A','cert':'c'}]}]}
    import logic
    old=logic.httpx.get
    logic.httpx.get=lambda *a,**k:R()
    try:
        kit.market='https://market.ourolabs.ai'; kit.name='x'; kit.shop_url='https://x'; kit.token=lambda r:'t'; kit.sign_jwt=lambda p,r:'jwt'
        a=run({'text':'소파 보여줘'},kit)
        assert '푸른 소파' in a['reply'] and '600' in a['reply']
        b=run({'text':'소파 결제할게'},kit)
        assert b['data']['checkout_jwt']=='jwt'
    finally: logic.httpx.get=old