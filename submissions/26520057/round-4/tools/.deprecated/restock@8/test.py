def test(run,kit):
    class K:
        market=kit.market
        testing=True
        def token(self,r): return 'x'
        def pay(self,*a,**k): raise AssertionError('must not pay')
    import httpx
    old=httpx.post
    class R:
        status_code=402
        def json(self): return {'to':'0x0','wei':90000,'data':'0x'}
        text='quote'
    httpx.post=lambda *a,**k:R()
    try:
        r=run({'skus':['G000f6cda'],'qty':1,'budget':30000},K())
        assert r['spent']==0
    finally: httpx.post=old
