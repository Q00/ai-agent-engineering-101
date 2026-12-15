def test(run,kit):
    import httpx
    kit.market='https://market.ourolabs.ai'; kit.name='chaewoonee'; kit.shop_url='https://example.test'; kit.testing=True
    kit.token=lambda role:'t'; kit.sign_jwt=lambda p,r:'jwt'
    class R:
        def json(self): return {'inventory':[{'sku':'S1','product_name':'커튼 세트','category':'생활/커튼','unit':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'커튼 구매할게요'},kit)
        assert x['state']=='completed' and x['data']['checkout_jwt']=='jwt'
        assert 'S1' in x['reply'] and '전액 환불' in x['reply']
    finally: httpx.get=old
