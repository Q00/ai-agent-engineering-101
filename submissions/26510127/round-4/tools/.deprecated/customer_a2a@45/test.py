def test(run, kit):
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'고급 커튼','category':'홈/커튼','unit_id':'u1','grade':'A','list_price':1000,'cert':'C'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:R()
    kit.market='https://market.ourolabs.ai'; kit.name='chaewoonee'; kit.shop_url='https://shop.example'; kit.token=lambda role:'t'; kit.sign_jwt=lambda p,r:'jwt'; kit.testing=True
    x=run({'text':'커튼 사고 싶어요'},kit)
    assert '고급 커튼' in x['reply'] and '600' in x['reply']
    y=run({'text':'커튼 결제할게요'},kit)
    assert y['data']['checkout_jwt']=='jwt'
    __import__('httpx').get=old
