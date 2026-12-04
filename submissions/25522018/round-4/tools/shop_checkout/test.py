def test(run,kit):
    import httpx,time,datetime
    old=httpx.get
    class R:
        def __init__(self,units): self.units=units
        def raise_for_status(self): pass
        def json(self): return {'units':self.units}
    args={'authorization':'approved','unit':'u1','sku':'A','price':300}
    def stock(exp,kind='food'):
        httpx.get=lambda *a,**kw:R([{'unit':'u1','sku':'A','kind':kind,'expires_at':exp,'cert':{'proof':'x'}}])
    try:
        stock(time.time()+3600)
        assert not run({'unit':'u1','sku':'A','price':300},kit)['ok']
        assert not run(dict(args,sku='B'),kit)['ok']
        assert not run(dict(args,price=True),kit)['ok']
        assert not run(dict(args,unit='missing'),kit)['ok']
        assert run(args,kit)['ok']
        stock(datetime.datetime.fromtimestamp(time.time()+3600,datetime.timezone.utc).isoformat().replace('+00:00','Z'))
        assert run(args,kit)['ok']
        stock(str(time.time()+3600)); assert run(args,kit)['ok']
        stock(time.time()-1); assert not run(args,kit)['ok']
        stock('2099-01-01T00:00:00'); assert not run(args,kit)['ok']
        stock(float('nan')); assert not run(args,kit)['ok']
        stock(None); assert not run(args,kit)['ok']
        stock(None,'goods'); assert run(args,kit)['ok']
        stock(None,'unknown'); assert not run(args,kit)['ok']
        httpx.get=lambda *a,**kw:R([{'unit':'u1','sku':'A','kind':'goods','expires_at':None}]*2)
        assert not run(args,kit)['ok']
        def fail(*a,**kw): raise RuntimeError('offline')
        httpx.get=fail
        assert not run(args,kit)['ok']
    finally: httpx.get=old
