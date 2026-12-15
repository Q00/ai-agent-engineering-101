def test(run, kit):
    class R:
        def json(self):
            return {'inventory':[{'sku':'S1','product_name':'겨울 소파','category':'가구/소파','grade':'A','list_price':1000,'unit_id':'u1','cert':'c'}]}
    import httpx
    old=httpx.get
    httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 구매할게'},kit)
        assert 'checkout_jwt' in x['data']
        assert x['reply'].find('600')>=0
        assert '전액 환불' in x['reply']
    finally: httpx.get=old