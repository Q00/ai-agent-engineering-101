def test(run, kit):
    import json
    kit.market='https://market.ourolabs.ai'; kit.name='chaewoonee'; kit.shop_url='https://shop.test'; kit.testing=True
    kit.token=lambda role:'tok'; kit.sign_jwt=lambda p,r: json.dumps(p,ensure_ascii=False)
    class R:
        def json(self): return {'inventory':[{'sku':'S1','product_name':'폭신한 소파','category':'가구/소파','list_price':1000,'unit_id':'u1','grade':'A','cert':'c1'},{'sku':'S1','product_name':'폭신한 소파','category':'가구/소파','list_price':1000,'unit_id':'u2','grade':'B'}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 결제할게'},kit); assert x['data']['checkout_jwt']; p=json.loads(x['data']['checkout_jwt']); assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']=='https://shop.test' and p['private'] is True and p['claim']=='A'
        y=run({'text':'없는 커튼'},kit); assert '현재 보유 카테고리' in y['reply']
    finally: httpx.get=old