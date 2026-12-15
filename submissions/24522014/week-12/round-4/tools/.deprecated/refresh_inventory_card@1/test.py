def test(run, kit):
    r=run({'test_units':[{'sku':'a','name':'2026 햅쌀 5kg 특별상품','grade':'A','expires_at':9999999999},{'sku':'a','name':'2026 햅쌀 5kg 특별상품','grade':'B','expires_at':9999999999},{'sku':'b','name':'버린 것','grade':'expired','expires_at':9999999999},{'sku':'c','name':'지난 상품','grade':'A','expires_at':1}]},kit)
    assert r['description'].endswith('2개')
    assert r['description'].startswith('2026 햅쌀 5kg 특별상품'[:20])
    assert '버린' not in r['description'] and '지난' not in r['description']
