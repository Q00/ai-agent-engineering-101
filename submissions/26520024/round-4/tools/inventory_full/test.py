def test(run, kit):
    g = run.__globals__
    NOW = 1795535000.0
    inv = {'balance': 123, 'units': [
        {'unit': 'u-old', 'sku': 'G00000001', 'name': '오래된 두부', 'kind': 'food', 'cost': 1000, 'list_price': 3000, 'expires_at': NOW - 10, 'grade': 'C'},
        {'unit': 'u-goods', 'sku': 'G00000002', 'name': '휴지통세트 아주 긴 이름입니다 스무자 넘게 길어요', 'kind': 'goods', 'cost': 5000, 'list_price': 19900, 'expires_at': None, 'grade': 'A'},
        {'unit': 'u-food', 'sku': 'G00000003', 'name': '취나물', 'kind': 'food', 'cost': 2000, 'list_price': 4000, 'expires_at': NOW + 36000, 'grade': 'B'}]}
    g['load_inventory'] = lambda kit: (inv, None, None)
    g['load_restock_now'] = lambda kit: (NOW, 'restock', None)
    r = run({}, kit)
    assert r['ok'] is True and r['count'] == 2, r
    assert r['units'][0]['unit'] == 'u-food' and r['units'][0]['hours_left'] == 10.0
    assert r['units'][1]['unit'] == 'u-goods' and r['units'][1]['hours_left'] is None
    assert len(r['units'][1]['name']) == 20
    assert r['dropped_expired'] == 1 and r['balance'] == 123
    r2 = run({'skus': ['G00000002']}, kit)
    assert r2['count'] == 1 and r2['units'][0]['sku'] == 'G00000002'
    g['load_inventory'] = lambda kit: (None, None, {'ok': False, 'status': 401, 'error': 'no'})
    r3 = run({}, kit)
    assert r3['ok'] is False and r3['status'] == 401
