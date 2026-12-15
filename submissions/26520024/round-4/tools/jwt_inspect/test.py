import base64, json


def _b(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def test(run, kit):
    g = run.__globals__
    g['load_inventory'] = lambda k: {'units': [{'unit': 'u-abc123', 'sku': 'G0123abcd', 'grade': 'B'}]}
    g['load_offers_log'] = lambda: None
    payload = {'id': 'co-1', 'item': 'G0123abcd', 'unit': 'u-abc123', 'price': 1500, 'task': 't-1x',
               'currency': 'credits', 'iat': 1795638000, 'shop': kit.name, 'shop_url': kit.shop_url,
               'claim': 'B', 'warranty_hours': 24, 'note': '취나물'}
    tok = _b({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b(payload) + '.sig'
    assert '=' not in tok
    r = run({'jwt': tok}, kit)
    assert r['ok'] is True and r['failed'] == [], r
    assert r['payload']['item'] == 'G0123abcd' and isinstance(r['checks'], dict)
    bad = dict(payload, price='1500', claim='A')
    r2 = run({'jwt': _b({'alg': 'EIP191'}) + '.' + _b(bad) + '.x'}, kit)
    assert r2['ok'] is False and 'price_int' in r2['failed'] and 'claim_grade' in r2['failed'], r2
    r3 = run({'jwt': 'garbage!!not.a.jwt'}, kit)
    assert r3['ok'] is False and 'error' in r3, r3
    assert run({'jwt': 'nodots'}, kit)['ok'] is False
    assert run({}, kit) == {'ok': False, 'error': 'no jwt'}
    old = dict(payload, unit='u-gone')
    tok_old = _b({'alg': 'EIP191', 'typ': 'JWT'}) + '.' + _b(old) + '.s'
    g['load_offers_log'] = lambda: {'now': 1795638696.0, 'log': [
        {'result': {}, 'detail': {'payload': old, 'jwt': tok_old, 'checks': {}}},
        {'result': {}, 'detail': {'payload': payload, 'jwt': tok, 'checks': {}}},
        {'result': {'flag': 'no_offer'}, 'detail': None}]}
    r6 = run({}, kit)
    assert r6['ok'] is True and r6['source'] == 'offers_log.json' and r6['entry_index'] == 1, r6
    g['load_offers_log'] = lambda: [{'data': {'checkout_jwt': tok_old}}, {'jwt': 'x'}]
    r7 = run({}, kit)
    assert r7['entry_index'] == 0 and 'unit_in_stock' in r7['failed'], r7
    g['load_offers_log'] = lambda: {'now': 1, 'log': [{'result': {}, 'detail': None}]}
    assert run({}, kit) == {'ok': False, 'error': 'no jwt'}
    def boom():
        raise ValueError('bad json')
    g['load_offers_log'] = boom
    assert run({}, kit)['ok'] is False
