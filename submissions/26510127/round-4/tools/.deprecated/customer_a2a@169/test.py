def test(run, kit):
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','product_name':'겨울 소파','category':'가구/소파','list_price':1000,'unit_id':'u1','grade':'A','cert':'c1'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 살게요','task_id':'t1'},kit)
        assert x['state']=='completed' and 'checkout_jwt' in x['data']
        y=run({'text':'없는 굴비 있나요?'},kit)
        assert y['state']=='completed'
    finally: httpx.get=old