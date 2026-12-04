def test(run,kit):
    import httpx,time
    old=httpx.get
    class R:
        def raise_for_status(self): pass
        def json(self): return {'units':[{'unit':'u1','sku':'A','kind':'food','expires_at':time.time()+3600,'cert':{'proof':'x'}}]}
    try:
        httpx.get=lambda *a,**kw:R()
        assert not run({'unit':'u1','sku':'A','price':300},kit)['ok']
        assert not run({'authorization':'approved','unit':'u1','sku':'B','price':300},kit)['ok']
        assert not run({'authorization':'approved','unit':'u1','sku':'A','price':True},kit)['ok']
        assert not run({'authorization':'approved','unit':'missing','sku':'A','price':300},kit)['ok']
        result=run({'authorization':'approved','unit':'u1','sku':'A','price':300},kit)
        assert result['ok'] and result['checkout_jwt'] and result['price']==300
        class Expired(R):
            def json(self): return {'units':[{'unit':'u1','sku':'A','kind':'food','expires_at':time.time()-1}]}
        httpx.get=lambda *a,**kw:Expired()
        assert not run({'authorization':'approved','unit':'u1','sku':'A','price':300},kit)['ok']
        def fail(*a,**kw): raise RuntimeError('offline')
        httpx.get=fail
        assert not run({'authorization':'approved','unit':'u1','sku':'A','price':300},kit)['ok']
    finally: httpx.get=old
