def test(run, kit):
    assert run({'x':1},kit)['error']=='unexpected arguments'
    import httpx
    old=httpx.Client
    class Resp:
        def __init__(self, result): self.result=result
        def raise_for_status(self): pass
        def json(self): return {'result':self.result}
    class Fake:
        def __init__(self,*a,**kw): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def post(self,url,json): return Resp(hex(450815) if json['method']=='eth_chainId' else hex(123))
    try:
        httpx.Client=Fake
        out=run({},kit)
        assert out['chain_id']==450815 and out['balance_wei']=='123'
    finally: httpx.Client=old
