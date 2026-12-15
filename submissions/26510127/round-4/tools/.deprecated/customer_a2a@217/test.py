def test(run, kit):
    import json
    kit.market='https://market.ourolabs.ai'; kit.name='chaewoonee'; kit.shop_url='https://example.test/'
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'고급 소파','category':'가구/소파','grade':'A','unit':'u1','list_price':1000,'cert':'c'}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    kit.token=lambda role:'t'; kit.sign_jwt=lambda p,role: (json.dumps(p,ensure_ascii=False) if p else '')
    try:
        a=run({'text':'소파 구매할게','task_id':'t1'},kit)
        assert a['state']=='completed' and 'checkout_jwt' in a['data']
        p=json.loads(a['data']['checkout_jwt'])
        assert set(p)=={'id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private'}
        assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['shop_url']==kit.shop_url
    finally: httpx.get=old