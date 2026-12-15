def test(run, kit):
    g = run.__globals__
    NOW = 1795681553
    written = {}
    g['load_restock'] = lambda k: ({'now': NOW, 'open': False, 'opens_at': NOW + 600}, None)
    g['load_inventory'] = lambda k: {'balance': 4052578, 'units': [
        {'sku': 'tofu', 'name': '두부 300g', 'unit': 'u1', 'grade': 'B', 'expires_at': NOW + 3 * 3600},
        {'sku': 'tofu', 'name': '두부 300g', 'unit': 'u2', 'grade': 'A', 'expires_at': NOW + 30 * 3600},
        {'sku': 'water', 'name': '생수 2L', 'unit': 'u3', 'grade': 'A'},
        {'sku': 'bread', 'name': '단팥빵', 'unit': 'u4', 'grade': 'C', 'expires_at': NOW - 10}]}
    g['write_detail'] = lambda rows: written.update(rows)
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['now_source'] == 'restock'
    assert r['balance'] == 4052578
    assert r['unit_count'] == 4
    assert r['expired_count'] == 1 and r['no_expiry_count'] == 1
    assert [x['unit'] for x in r['expiring_6h']] == ['u1']
    assert r['by_sku_top'][0] == {'sku': 'tofu', 'n': 2}
    assert len(written['units']) == 4
    import json
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
    g['load_inventory'] = lambda k: {'_error': 'inventory status 401', '_status': 401}
    r2 = run({}, kit)
    assert r2['ok'] is False and r2['status'] == 401
