import base64, json


def _b(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def test(run, kit):
    g = run.__globals__
    g['load_inventory'] = lambda k: {'units': [{'unit': 'u-abc123', 'sku': 'G0123abcd', 'grade': 'B'}]}
    g['load_offers_log'] = lambda: []
    payload = {'id': 'co-1', 'item': 'G0123abcd', 'unit': 'u-abc123', 'price': 1500, 'task': 't-1x',
               'currency': 'credits', 'iat': 1795638000, 'shop': kit.name, 'shop_url': kit.shop_url,
               'claim': 'B', 'warranty_hours': 24}
    tok = _b({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b(payload) + '.sig'
    r = run({'jwt': tok}, kit)
    assert r['payload']['item'] == 'G0123abcd', r
    assert r['ok'] is True and r['failed'] == [], r
    assert isinstance(r['checks'], dict)
    bad = dict(payload, price='1500', claim='A')
    r2 = run({'jwt': _b({'alg': 'EIP191'}) + '.' + _b(bad) + '.x'}, kit)
    assert r2['ok'] is False and 'price_int' in r2['failed'] and 'claim_grade' in r2['failed'], r2
    r3 = run({'jwt': 'garbage!!not.a.jwt'}, kit)
    assert r3['ok'] is False and 'error' in r3, r3
    r4 = run({'jwt': 'nodots'}, kit)
    assert r4['ok'] is False
    r5 = run({}, kit)
    assert r5 == {'ok': False, 'error': 'no jwt'}, r5
    g['load_offers_log'] = lambda: [{'data': {'checkout_jwt': tok}}]
    r6 = run({}, kit)
    assert r6['ok'] is True and r6['source'] == 'offers_log.json', r6
