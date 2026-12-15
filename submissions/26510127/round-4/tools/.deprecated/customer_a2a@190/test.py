def test(run,kit):
    calls=[]
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼 세트','category':'생활/커튼','grade':'A','list_price':1000,'unit_id':'u1','cert':'c1'}]}
    old=__import__('httpx').get
    __import__('httpx').get=lambda *a,**k:(calls.append(a[0]) or R())
    try:
        x=run({'text':'커튼 구매할게요'},kit)
        assert len(calls)==1
        assert x['data']['checkout_jwt'] and x['state']=='completed'
        y=run({'text':'없는 소파'},kit)
        assert y['state']=='completed'
    finally: __import__('httpx').get=old