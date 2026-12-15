def test(run,kit):
    import json
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','unit_id':'U1','grade':'A','price':1000,'cert':{'x':1}},{'sku':'S2','name':'좋은 이불','category':'침구/이불','unit_id':'U2','grade':'B','price':800}]}
    kit.market='https://market.ourolabs.ai'; kit.token=lambda role:'tok'; kit.name='chaewoonee'; kit.shop_url='https://shop'; kit.sign_jwt=lambda p,r:'jwt'; kit.testing=True
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 있나요?'},kit); assert '고급 소파' in x['reply'] and '1개' in x['reply'] and '600' in x['reply'] and '전액 환불' in x['reply']
        y=run({'text':'소파 결제할게요'},kit); assert y['data']['checkout_jwt']=='jwt' and y['state']=='completed'
        z=run({'text':'전자제품'},kit); assert '가구/소파' in z['reply'] and '침구/이불' in z['reply']
    finally: httpx.get=old