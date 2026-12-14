def test(run, kit):
    import httpx
    class R:
        def json(self): return {'units':[]}
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    class K:
        market='http://fake';shop_url='http://shop'
        def token(self,x):return 't'
    try: assert isinstance(run({'text':'재고 있나요?','claimed_from':'test'},K()),dict)
    finally:httpx.get=old
