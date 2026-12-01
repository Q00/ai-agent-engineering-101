def test(run, kit):
    cat = [
        {'sku': 'T1', 'name': '백미 10kg', 'category': '식품/곡물/쌀', 'list_price': 15000, 'kind': 'food', 'shelf_hours': 2160},
        {'sku': 'T2', 'name': '보리차 티백', 'category': '식품/커피/차', 'list_price': 8000, 'kind': 'food', 'shelf_hours': 2160},
        {'sku': 'T3', 'name': '구운계란 10구', 'category': '식품/계란', 'list_price': 6000, 'kind': 'food', 'shelf_hours': 96},
        {'sku': 'T4', 'name': '면봉', 'category': '생활/면봉', 'list_price': 3000, 'kind': 'goods', 'shelf_hours': 0},
        {'sku': 'T5', 'name': '맛있는우유GT 190ml x 24개', 'category': '식품/계란/우유', 'list_price': 14980, 'kind': 'food', 'shelf_hours': 96},
    ]
    inv = {'restock': {'opens_at': 1795521851, 'closes_at': 1795522031, 'open': False}}
    r = run({'dry_run': True, 'catalog': cat, 'inventory': inv}, kit)
    assert r['dry_run'] is True
    skus = [p['sku'] for p in r['plan']]
    assert 'T1' in skus and 'T2' in skus and 'T3' in skus
    assert 'T4' not in skus
    assert 'T5' not in skus
    eggs = [p for p in r['plan'] if p['sku'] == 'T3'][0]
    assert 1 <= eggs['qty'] <= 2
    rice = [p for p in r['plan'] if p['sku'] == 'T1'][0]
    assert 3 <= rice['qty'] <= 5
    assert r['est_total'] > 0
    return True
