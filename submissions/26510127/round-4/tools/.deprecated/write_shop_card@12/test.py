def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'result':{'units':[{'sku':'S1','name':'테스트','category':'용품','grade':'A'}]}}
    httpx=__import__('httpx')
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        o=run({},kit)
        assert o['ok'] and o['skus']==1
    finally:
        httpx.get=old