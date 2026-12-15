def test(run, kit):
    kit.test_inventory={'units':[{'sku':'G3314c8d9','name':'G3314c8d9','grade':'B','quantity':1,'expiry':'2026-12-31'}]}
    r=run({'text':'G3314c8d9 재고 있나요?','data':{}},kit)
    assert r['state']=='completed' and '등급 B' in r['reply'] and '1개' in r['reply']
    r=run({'text':'그럼 구매할게요','data':{}},kit)
    assert r.get('defer') is True
