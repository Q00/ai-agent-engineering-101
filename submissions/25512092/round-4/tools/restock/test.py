def test(run, kit):
    cat = [
        {'sku': 'R1', 'name': '신라면 5개입', 'kind': 'food', 'list_price': 4500, 'shelf_hours': 4380, 'category': '식품>라면', 'grade': 'A'},
        {'sku': 'W1', 'name': '생수 2L', 'kind': 'food', 'list_price': 1500, 'shelf_hours': 8760, 'category': '식품>생수'},
        {'sku': 'F1', 'name': '두부', 'kind': 'food', 'list_price': 2500, 'shelf_hours': 120, 'category': '식품>두부'},
    ]
    r = run({'dry_run': True, 'catalog': cat, 'inventory': {'units': [], 'restock': {'open': False}}}, kit)
    assert r.get('dry_run') is True, r
    groups = [p['group'] for p in r['plan']]
    assert '라면' in groups, r
    assert all(p['sku'] != 'W1' for p in r['plan']), r
    assert all(p['sku'] != 'F1' for p in r['plan']), r
    return True
