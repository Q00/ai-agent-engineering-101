def test(run,kit):
    import httpx,json
    class R:
        def json(self): return {'units':[{'unit':'u','sku':'G1','name':'쌈채소','cost':5000,'expires_at':None,'grade':'A'}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    class K:
        market='http://x';shop_url='http://s'
        def token(self,x):return 't'
        def sign_jwt(self,x,r):return json.dumps(x)
    try: assert isinstance(run({'text':'쌈채소 주세요','claimed_from':'t'},K()),dict)
    finally:httpx.get=old