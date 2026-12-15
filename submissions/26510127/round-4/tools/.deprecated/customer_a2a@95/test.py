def test(run,kit):
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','name':'소파','category':'가구>거실','list_price':1000,'grade':'A','units':[{'id':'u1','grade':'A','cert':'c'}]}]}
    import logic
    old=logic.httpx.get; logic.httpx.get=lambda *a,**k:R()
    try:
        a=run({'text':'소파 있나요?'},kit); assert '소파' in a['reply'] and '600' in a['reply']
        b=run({'text':'소파 구매할게요'},kit); p=b['data']['checkout_jwt']; assert p
    finally: logic.httpx.get=old