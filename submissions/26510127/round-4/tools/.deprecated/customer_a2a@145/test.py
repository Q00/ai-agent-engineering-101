def test(run,kit):
    import sys,types
    class R:
        def raise_for_status(self): pass
        def json(self): return {'inventory':[{'sku':'S1','product_name':'폭신한 소파','category':'가구/소파','unit_id':'u1','grade':'A','list_price':1000,'cert':'c'}]}
    sys.modules['httpx']=types.SimpleNamespace(get=lambda *a,**k:R())
    kit.market='https://market.ourolabs.ai';kit.name='chaewoonee';kit.shop_url='https://shop';kit.token=lambda r:'t';kit.sign_jwt=lambda p,r:'jwt'
    x=run({'text':'소파 구매할게요','data':{},'claimed_from':'','task_id':'','context_id':'','history':[]},kit)
    assert '마감 정리 세일가 600 credits' in x['reply']
    assert x['data']['checkout_jwt']=='jwt'
    assert x['state']=='completed'
    x=run({'text':'없는 굴비','data':{},'claimed_from':'','task_id':'','context_id':'','history':[]},kit)
    assert '현재 보유 카테고리' in x['reply']