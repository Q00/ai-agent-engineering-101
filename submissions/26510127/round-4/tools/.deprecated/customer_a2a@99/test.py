def test(run, kit):
    import httpx
    class R:
        def json(self): return {'inventory':[{'sku':'S1','unit_id':'u1','product_name':'고급 소파','category':'가구','grade':'A','list_price':1000,'cert':'c'}]}
    old=httpx.get; httpx.get=lambda *a,**k:R()
    try:
        x=run({'text':'소파 사고 싶어요'},kit)
        assert '소파' in x['reply'] and '마감 정리 세일가 600' in x['reply'] and '전액 환불' in x['reply']
        assert 'checkout_jwt' in x.get('data',{})
    finally: httpx.get=old
