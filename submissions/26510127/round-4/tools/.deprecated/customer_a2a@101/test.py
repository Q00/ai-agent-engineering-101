def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'겨울 이불','category':'침구','grade':'A','list_price':1000,'unit':'U1','cert':'C'}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'이불 결제'},kit)
        assert '이불' in x['reply']
        assert 'checkout_jwt' in x['data']
    finally: httpx.get=old