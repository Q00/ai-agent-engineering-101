def test(run, kit):
    cat = [
        {'sku': 'R1', 'name': '백미 쌀 10kg', 'category': '식품>곡물>쌀', 'list_price': 15000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'E1', 'name': '신선 계란 30구', 'category': '식품>계란', 'list_price': 8000, 'kind': 'food', 'shelf_hours': 96},
        {'sku': 'K1', 'name': '카메다 우스야끼 새우 70g', 'category': '식품>기타 가공식품>과자', 'list_price': 3000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'X1', 'name': '면봉 100개', 'category': '생활>위생', 'list_price': 2000, 'kind': 'goods', 'shelf_hours': 0},
    ]
    r = run({'dry_run': True, 'catalog': cat, 'inventory': {'restock': {'open': False, 'opens_at': 0, 'closes_at': 0}}}, kit)
    assert r['mode'] == 'dry_run'
    skus = [p['sku'] for p in r['plan']]
    assert 'R1' in skus
    assert 'X1' not in skus
    assert r['count'] >= 1
    r2 = run({'dry_run': True, 'catalog': {'items': cat}, 'inventory': {'restock': {'open': False}}}, kit)
    assert r2['count'] == r['count']
    return True
