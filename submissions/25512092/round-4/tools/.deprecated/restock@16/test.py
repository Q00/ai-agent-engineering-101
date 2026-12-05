def test(run, kit):
    cat = [
        {'sku': 'S1', 'name': '시골 쌀 10kg', 'category': '식품>곡물>쌀', 'list_price': 24000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'E1', 'name': '신선 계란 30구', 'category': '식품>계란', 'list_price': 9000, 'kind': 'food', 'shelf_hours': 96},
        {'sku': 'B1', 'name': '보리차 티백', 'category': '식품>커피/차', 'list_price': 6000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'K1', 'name': '국수 소면 1kg', 'category': '식품>국수/파스타/누들', 'list_price': 4000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'X1', 'name': '면봉', 'category': '생활>면봉', 'list_price': 3000, 'kind': 'goods', 'shelf_hours': None},
    ]
    inv = {'round': 4, 'restock': {'open': False, 'opens_at': 1795521851, 'closes_at': 1795522031}, 'surge': []}
    out = run({'dry_run': True, 'catalog': cat, 'inventory': inv}, kit)
    assert out['count'] >= 1, out
    skus = [p['sku'] for p in out['plan']]
    assert 'X1' not in skus, out
    assert all(p['qty'] >= 1 and p['est'] >= 10000 for p in out['plan']), out
    assert out['total'] <= 300000, out
    assert out['opens_at'] == 1795521851, out
    out2 = run({'dry_run': True, 'catalog': {'items': cat}, 'inventory': inv}, kit)
    assert out2['count'] == out['count'], out2
    return True
