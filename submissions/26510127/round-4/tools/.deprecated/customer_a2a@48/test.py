def test(run,kit):
    class R:
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 소파','category':'가구/소파','unit':'U1','grade':'A','list_price':1000,'cert':'C'}]}
    httpx=__import__('httpx'); old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 사고 싶어요'},kit)
        assert x.get('state')=='completed' and x.get('data',{}).get('checkout_jwt') and x.get('reply')
    finally: httpx.get=old