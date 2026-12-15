def test(run, kit):
    import httpx
    class Resp:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','name':'커튼','category':'홈/커튼','list_price':1000,'grade':'A','unit_id':'u1','cert':'c1'},{'sku':'S2','name':'소파','category':'홈/가구','list_price':2000,'grade':'B','unit_id':'u2'}]}
    old=httpx.get; httpx.get=lambda *a,**k: Resp()
    try:
        x=run({'text':'커튼 결제할게'},kit)
        assert isinstance(x.get('data',{}).get('checkout_jwt'),str)
        assert '커튼' in x['reply'] and '마감 정리 세일' in x['reply'] and '전액 환불' in x['reply']
        y=run({'text':'없는 굴비'},kit)
        assert '현재 보유 카테고리' in y['reply']
    finally: httpx.get=old