def test(run, kit):
    cat = [
        {'sku': 'HELD1', 'name': '라면 보유 A', 'category': '식품>기타 가공식품>국수/파스타/누들', 'list_price': 5000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'R1', 'name': '라면 신규 B', 'category': '식품>기타 가공식품>국수/파스타/누들', 'list_price': 5000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'W1', 'name': '생수 2L x 6', 'category': '식품>음료>주스/코코아/생수', 'list_price': 6000, 'kind': 'food', 'shelf_hours': 4320},
        {'sku': 'T1', 'name': '참치 통조림 100g', 'category': '식품>통조림>통조림캔', 'list_price': 9000, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'B1', 'name': '식빵 1kg', 'category': '식품>제과>빵', 'list_price': 6000, 'kind': 'food', 'shelf_hours': 72},
        {'sku': 'X9', 'name': '세제', 'category': '생활용품', 'list_price': 9000, 'kind': 'goods', 'shelf_hours': 0},
    ]
    inv = {'restock': {'open': True, 'opens_at': 0, 'closes_at': 0}, 'units': [{'sku': 'HELD1'}]}
    out = run({'dry_run': True, 'catalog': cat, 'inventory': inv}, kit)
    skus = [p['sku'] for p in out['plan']]
    assert 'HELD1' not in skus
    assert 'R1' in skus
    assert 'X9' not in skus
    assert out['est_total'] <= 300000
