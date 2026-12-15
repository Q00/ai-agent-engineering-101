import json

def test(run, kit):
    g = run.__globals__
    NOW = 1795587000.0
    inv = {'units': [
        {'unit': 'u-tofu1', 'sku': 'G5c96ee78', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'grade': 'B', 'expires_at': NOW + 20*3600, 'cert': {'cert': {'unit': 'u-tofu1'}, 'sig': 'x'}},
        {'unit': 'u-tofu2', 'sku': 'G5c96ee78', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'grade': 'C', 'expires_at': NOW + 1800},
        {'unit': 'u-bin', 'sku': 'G15877e57', 'name': '휴지통세트', 'category': '청소용품', 'grade': 'A', 'expires_at': None},
        {'unit': 'u-st1', 'sku': 'G1a2b3c4d', 'name': '감자맛전분 1kg', 'category': '식품>가루', 'grade': 'B', 'expires_at': None},
        {'unit': 'u-rc1', 'sku': 'G08f8a849', 'name': '쌀 10kg', 'category': '식품>곡물', 'grade': 'C', 'expires_at': None}]}
    prices = {'by_sku': {'G5c96ee78': {'u-tofu1': {'ask': 3800, 'floor': 3500, 'haggle_min': 3600}, 'u-tofu2': {'ask': 100, 'floor': 90}},
                         'G1a2b3c4d': {'u-st1': {'ask': 4000, 'floor': 550}},
                         'G08f8a849': {'u-rc1': {'ask': 12500, 'floor': 635, 'haggle_min': 12500}}},
              'floors': {'G5c96ee78': 3500, 'G1a2b3c4d': 550, 'G08f8a849': 635}}
    assert 'load_handler_matcher' not in g
    g['load_inventory'] = lambda k: inv
    g['load_prices'] = lambda: prices
    g['load_now'] = lambda k: NOW
    r = run({'messages': ['두부 있어요?', '취나물 있어요?', '감자전분', '감자전분 있어요?', '쌀 B등급 하루 이상']}, kit)
    assert r['ok'], r
    assert r['matcher'] == 'local'
    a, b, s1, s2, rc = r['results']
    assert a['fee_floor'] == 3500 and a['haggle_min'] == 3600 and 'floor' not in a
    for s in (s1, s2):
        assert s.get('state') == 'completed' and s['unit'] == 'u-st1' and s['sku'] == 'G1a2b3c4d', s
    assert rc.get('unit') == 'u-rc1' and rc['grade'] == 'C', rc
    assert rc['reply'].startswith('쌀 B등급은 지금 없습니다'), rc
    assert rc['reply'].index('B등급은 지금 없습니다') < rc['reply'].index('C등급')
    assert a['state'] == 'completed' and a['sku'] == 'G5c96ee78'
    assert rc['state'] == 'completed'
    assert a['unit'] == 'u-tofu1' and type(a['price']) is int and a['price'] == 3800
    assert a['checks_failed'] == [], a
    assert b.get('flag') == 'no_offer'
    assert r['null_floor_skus'] == ['G15877e57']
    log = json.load(open('offers_log.json', encoding='utf-8'))
    p = log['log'][0]['detail']['payload']
    assert p['item'] == 'G5c96ee78' and isinstance(p['task'], str) and p['unit'] == 'u-tofu1' and p['claim'] == 'B'
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
