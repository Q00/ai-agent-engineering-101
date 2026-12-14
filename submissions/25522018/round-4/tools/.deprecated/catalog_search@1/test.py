def test(run,kit):
    import httpx
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return [{'sku':'a','name':'Baking Soda'},{'sku':'b','name':'Rice'}]
    try:
        httpx.get=lambda *a,**k:R()
        assert run({'terms':['soda']},kit)['items'][0]['sku']=='a'
        assert run({'terms':['missing']},kit)['count']==0
        assert not run({'terms':[]},kit)['ok']
        def fail(*a,**k): raise RuntimeError()
        httpx.get=fail
        assert not run({'terms':['rice']},kit)['ok']
    finally: httpx.get=old
