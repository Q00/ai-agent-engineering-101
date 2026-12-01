def test(run, kit):
    cat = [
        {'sku': 'G1', 'name': '[샘플] 쌀 10kg', 'category': '식품>곡물', 'list_price': 25000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G2', 'name': '[샘플] 계란 30구', 'category': '식품>계란', 'list_price': 9000, 'kind': 'food', 'shelf_hours': 96},
        {'sku': 'G3', 'name': '보리차 500ml', 'category': '식품>커피/차', 'list_price': 4000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G4', 'name': '커피 믹스', 'category': '식품>커피/차', 'list_price': 12000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G5', 'name': '컵누들 잔치국수', 'category': '식품>국수/파스타/누들', 'list_price': 3000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G6', 'name': '찌개용 장', 'category': '식품>장류', 'list_price': 8000, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G7', 'name': '[삼진] 김부각', 'category': '식품>가공/조리 해조류', 'list_price': 9600, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G8', 'name': '천일 볶음밥 300g', 'category': '식품>가공/조리 해조류', 'list_price': 10512, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G9', 'name': '콘치즈 과자', 'category': '식품>기타 가공식품>과자', 'list_price': 4752, 'kind': 'food', 'shelf_hours': 720},
        {'sku': 'G10', 'name': '통밀빵', 'category': '식품>빵', 'list_price': 3000, 'kind': 'food', 'shelf_hours': 72},
        {'sku': 'G11', 'name': '면봉', 'category': '생활>면봉', 'list_price': 2000, 'kind': 'goods', 'shelf_hours': None},
    ]
    inv = {'restock': {'open': True, 'closes_at': 9999999999}}
    r = run({'dry_run': True, 'catalog': {'items': cat}, 'inventory': inv}, kit)
    assert r['ok'] and r['dry_run']
    skus = [p['sku'] for p in r['purchases']]
    assert 'G8' not in skus
    assert 'G11' not in skus
    assert 'G7' in skus
    assert 1 <= len(skus) <= 8
    assert len(set(skus)) == len(skus)
    assert all(p['qty'] in (2, 5) for p in r['purchases'])
    assert r['total_estimated'] <= 300000
    return True
