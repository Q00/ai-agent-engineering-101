import json


def test(run, kit):
    catalog = [
        {'sku': 'G1', 'name': '아모스 세탁세제 3L', 'category': '생활용품>세제', 'kind': 'goods', 'list_price': 9000, 'shelf_hours': None},
        {'sku': 'G2', 'name': '2080 치약 120g 3개', 'category': '생활용품>구강용품', 'kind': 'goods', 'list_price': 4500, 'shelf_hours': None},
        {'sku': 'G3', 'name': '[본사공식] 몽베스트 생수 2Lx6', 'category': '식품>음료>생수', 'kind': 'food', 'list_price': 5400, 'shelf_hours': 720},
    ]
    demand = [
        {'category': '생활용품>세제', 'item': '세제', 'skus': 3, 'median_price': 9500, 'shelf_hours': None},
        {'category': '식품>음료>생수', 'item': '생수', 'skus': 9, 'median_price': 5400, 'shelf_hours': 720},
    ]
    r = run({'keywords': ['세제', '치약'], 'include_demand': True, 'catalog': catalog, 'demand': demand}, kit)
    assert r['counts']['matched'] == 2, r
    skus = sorted(m['sku'] for m in r['matched'])
    assert skus == ['G1', 'G2'], skus
    assert r['counts']['demand_matched'] == 1, r
    assert r['demand_rows'][0]['item'] == '세제'
    # no keywords -> nothing matched
    r2 = run({'keywords': [], 'catalog': catalog, 'demand': []}, kit)
    assert r2['counts']['matched'] == 0
    # category-only match
    r3 = run({'keywords': ['구강'], 'catalog': catalog}, kit)
    assert [m['sku'] for m in r3['matched']] == ['G2']
    return {'ok': True}
