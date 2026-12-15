def test(run,kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'고급 커튼','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'c1'},{'sku':'S1','product_name':'고급 커튼','category':'홈/커튼','unit_id':'u2','grade':'B','list_price':1000}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    kit.token=lambda r:'t'; kit.name='chaewoonee'; kit.shop_url='https://shop'; kit.sign_jwt=lambda p,r:'jwt'
    a=run({'text':'커튼 결제할게요'},kit)
    assert a['data']['checkout_jwt']=='jwt' and '커튼' in a['reply']
    b=run({'text':'없는 상품'},kit)
    assert '현재 보유 카테고리' in b['reply']
    httpx.get=old