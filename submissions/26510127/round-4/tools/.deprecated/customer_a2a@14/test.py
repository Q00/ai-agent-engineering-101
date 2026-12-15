def test(run,kit):
    assert callable(run)
    class R:
        def json(self): return {'inventory':[{'sku':'S1','unit_id':'U1','product_name':'폭신 소파','category':'가구/소파','grade':'A','list_price':1000,'cert':'C'}]}
    import httpx
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        o=run({'text':'소파 구매'},kit); assert 'checkout_jwt' in o['data']
        assert '현재 재고 카테고리' in run({'text':'없는상품'},kit)['reply']
    finally: httpx.get=old