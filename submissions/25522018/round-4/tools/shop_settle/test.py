def test(run,kit):
    import httpx
    old=httpx.post
    body={'order':{'id':'o'},'checkout_jwt':'jwt','checkout_mandate':{'mandate':{},'sig':'a'},'payment_mandate':{'mandate':{},'sig':'b'}}
    calls=[]
    class R:
        def __init__(self,status,data): self.status_code=status; self.data=data
        def json(self): return self.data
    try:
        def post(url,**kw):
            calls.append((url,kw)); return R(200,{'settled':True,'ledger':{'order':'o'}})
        httpx.post=post
        assert not run({'body':body},kit)['ok'] and not calls
        assert not run({'authorization':'approved','body':{}},kit)['ok'] and not calls
        out=run({'authorization':'approved','body':body},kit)
        assert out['ok'] and calls[0][1]['json']==body and calls[0][0].endswith('/api/settle')
        httpx.post=lambda *a,**kw:R(503,{'error':'offline'})
        assert run({'authorization':'approved','body':body},kit)['status']==503
        httpx.post=lambda *a,**kw:R(400,{'checks':{'signature':False}})
        assert not run({'authorization':'approved','body':body},kit)['ok']
        httpx.post=lambda *a,**kw:R(200,{'settled':False})
        assert not run({'authorization':'approved','body':body},kit)['ok']
        def fail(*a,**kw): raise RuntimeError('network')
        httpx.post=fail
        assert 'unknown' in run({'authorization':'approved','body':body},kit)['error']
    finally: httpx.post=old
