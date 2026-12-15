def test(run,kit):
    import types
    sample=[{'sku':'S1','product_name':'테스트 소파','category':'가구>소파','list_price':1000,'grade':'A','unit':'U1','cert':'C1'}]
    class R:
        def json(self): return {'inventory':sample}
    old=globals().get('httpx')
    globals()['httpx']=types.SimpleNamespace(get=lambda *a,**k:R())
    try:
        r=run({'text':'소파'},kit); assert '마감 정리 세일' in r['reply'] and '전액 환불' in r['reply']
        r=run({'text':'없는상품xyz'},kit); assert '현재 보유 카테고리' in r['reply']
        r=run({'text':'소파 구매할게요'},kit); assert 'checkout_jwt' in r['data']
    finally: globals()['httpx']=old