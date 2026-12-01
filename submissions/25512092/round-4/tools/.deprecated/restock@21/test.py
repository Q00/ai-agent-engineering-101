def test(run, kit):
    cat = [
        {'sku': 'Gca37a3a4', 'name': '[씨제이] 햇반 찰기가득 쌀밥 210g x 12', 'category': '식품>기타 가공식품>국수/파스타/누들', 'list_price': 15010, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'G9e5e6e38', 'name': '청정원 참치액 500g', 'category': '식품>조미료>액젓', 'list_price': 12000, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'G51896011', 'name': '사과당근주스 1L', 'category': '식품>음료>주스', 'list_price': 3900, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'G66ca9486', 'name': '부대찌개 밀키트 라면사리 포함', 'category': '식품>김치/반찬/즉석요리>찌개/탕류/장류', 'list_price': 15000, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'GR1', 'name': '신라면 5입', 'category': '식품>기타 가공식품>라면', 'list_price': 5000, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'GW1', 'name': '삼다수 생수 2L x 6', 'category': '식품>음료>생수', 'list_price': 6000, 'kind': 'food', 'shelf_hours': 8760},
        {'sku': 'GT1', 'name': '[하이트] 진로토닉워터300mlx(12패트)', 'category': '식품>음료>생수', 'list_price': 14900, 'kind': 'food', 'shelf_hours': 8760},
    ]
    inv = {'restock': {'open': False}, 'units': [{'sku': 'Gca37a3a4'}]}
    r = run({'dry_run': True, 'catalog': cat, 'inventory': inv}, kit)
    plan = r['plan']
    skus = [p['sku'] for p in plan]
    assert 'Gca37a3a4' not in skus
    assert 'G9e5e6e38' not in skus
    assert 'G51896011' not in skus
    assert 'G66ca9486' not in skus
    assert 'GT1' not in skus
    grp = {p['group']: p['sku'] for p in plan}
    assert grp.get('라면') == 'GR1'
    assert grp.get('생수') == 'GW1'
    assert r.get('dry_run') is True
    return True
