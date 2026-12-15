def test(run, kit):
    class R:
        def raise_for_status(self): pass
        def json(self): return {'result':{'units':[{'sku':'S1','name':'테스트','category':'테스트>용품','grade':'A'}]}}
    old=__import__('httpx').get; __import__('httpx').get=lambda *a,**k:R()
    try:
        out=run({},kit); assert out['ok'] and out['skus']==1
    finally: __import__('httpx').get=old