def test(run,kit):
    assert callable(run) and kit.testing
    class R:
        def __init__(self):self.n=0
        def json(self):
            return {'inventory':[{'sku':'S1','name':'초록 커튼','category':'생활/커튼','list_price':1000,'units':[{'id':'u1','grade':'A','cert':'c1'}]}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        out=run({'text':'커튼 구매할게요'},kit)
        assert out['state']=='completed' and 'checkout_jwt' in out['data']
        out=run({'text':'없는 상품'},kit)
        assert out['state']=='completed' and '현재 보유 카테고리' in out['reply']
    finally:httpx.get=old