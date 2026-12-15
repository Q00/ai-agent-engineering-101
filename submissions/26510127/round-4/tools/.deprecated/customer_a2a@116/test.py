def test(run, kit):
    import json
    old=__import__('httpx')
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','grade':'A','unit_id':'U1','cert':'C1','list_price':1000},{'sku':'S1','name':'고급 소파','category':'가구/소파','grade':'B','unit_id':'U2','list_price':1000}]}
    old.get=lambda *a,**k:R()
    kit.market='https://market.ourolabs.ai'; kit.name='x'; kit.shop_url='https://shop'; kit.token=lambda role:'t'; kit.sign_jwt=lambda p,r:'JWT'
    z=run({'text':'소파 구매할게요'},kit)
    assert z['data']['checkout_jwt']=='JWT' and z['state']=='completed'
    assert 'checkout' in z['reply'] and '전액 환불' in z['reply']
    z=run({'text':'없는 물건'},kit)
    assert '현재 보유 카테고리:' in z['reply']