def test(run, kit):
    class R:
        def json(self):
            return {'items':[{'sku':'S1','name':'빨간 커튼','category':'홈/커튼','grade':'A','unit_id':'u1','cert':'c1','list_price':1000},{'sku':'S1','name':'빨간 커튼','category':'홈/커튼','grade':'B','unit_id':'u2','list_price':1000}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    kit.token=lambda role:'t'; kit.sign_jwt=lambda p,r:'jwt'; kit.name='shop'; kit.shop_url='https://shop'; kit.market='https://market'
    a=run({'text':'커튼 있나요?'},kit); assert '빨간 커튼' in a['reply'] and '2개' in a['reply'] and '전액 환불' in a['reply']
    b=run({'text':'커튼 결제할게요'},kit); assert b['data']['checkout_jwt']=='jwt'
    httpx.get=old
