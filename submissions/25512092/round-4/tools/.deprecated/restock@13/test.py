def test(run, kit):
    cat = [
        {'sku': 'R1', 'name': '쌀 10kg', 'category': '식품 > 곡물', 'list_price': 12000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'E1', 'name': '계란 30구', 'category': '식품 > 계란', 'list_price': 7000, 'kind': 'food', 'shelf_hours': 96},
        {'sku': 'X1', 'name': '면봉', 'category': '생활 > 면봉', 'list_price': 2000, 'kind': 'goods', 'shelf_hours': 0},
    ]
    inv = {'restock': {'open': False, 'closes_at': 0}}
    r = run({'dry_run': True, 'catalog': cat, 'inventory': inv}, kit)
    assert r['ok'] is True
    skus = [p['sku'] for p in r['purchases']]
    assert 'R1' in skus
    assert 'E1' in skus
    assert 'X1' not in skus
    assert r['total_estimated'] > 0
    return True
