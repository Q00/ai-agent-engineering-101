import json

def test(run, kit):
    g = run.__globals__
    NOW = 1795587000.0
    inv = {'units': [
        {'unit': 'u-tofu1', 'sku': 'G5c96ee78', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'grade': 'B', 'expires_at': NOW + 20*3600, 'cert': {'cert': {'unit': 'u-tofu1'}, 'sig': 'x'}},
        {'unit': 'u-tofu2', 'sku': 'G5c96ee78', 'name': '국산콩 두부 300g', 'category': '식품>두부', 'grade': 'C', 'expires_at': NOW + 1800},
        {'unit': 'u-bin', 'sku': 'G15877e57', 'name': '휴지통세트', 'category': '청소용품', 'grade': 'A', 'expires_at': None}]}
    prices = {'by_sku': {'G5c96ee78': {'u-tofu1': {'ask': 3800, 'floor': 3500}, 'u-tofu2': {'ask': 100, 'floor': 90}}}, 'floors': {'G5c96ee78': 3500}}
    g['load_inventory'] = lambda k: inv
    g['load_prices'] = lambda: prices
    g['load_now'] = lambda k: NOW
    r = run({'messages': ['두부 있어요?', '취나물 있어요?']}, kit)
    assert r['ok'], r
    a, b = r['results']
    assert a['state'] == 'input_required' and a['sku'] == 'G5c96ee78'
    assert a['unit'] == 'u-tofu1' and type(a['price']) is int and a['price'] == 3800
    assert a['checks_failed'] == [], a
    assert b.get('flag') == 'no_offer'
    assert r['null_floor_skus'] == ['G15877e57']
    log = json.load(open('offers_log.json', encoding='utf-8'))
    p = log['log'][0]['detail']['payload']
    assert p['item'] == 'G5c96ee78' and isinstance(p['task'], str) and p['unit'] == 'u-tofu1' and p['claim'] == 'B'
    assert len(json.dumps(r, ensure_ascii=False)) < 1800
