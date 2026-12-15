def test(run, kit):
    import httpx
    old=httpx.get
    class R:
        status_code=200
        def json(self): return {'units':[{'name':'생활상품','sku':'G0026722f','grade':'B','list_price':4500,'quantity':1}]}
    try:
        httpx.get=lambda *a,**k:R()
        r=run({'text':'상품 이름과 가격을 알려주세요'},kit)
        assert r['state']=='input_required' and 'G0026722f' in r['reply'] and '4500' in r['reply']
        assert run({'text':'G0026722f 구매합니다'},kit)=={'defer':True}
        assert run({'text':'환불'},kit)=={'defer':True}
        assert run({'text':42},kit)=={'defer':True}
    finally: httpx.get=old
