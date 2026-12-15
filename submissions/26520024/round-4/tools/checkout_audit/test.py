import json, base64


def b64(o):
    return base64.urlsafe_b64encode(json.dumps(o, separators=(',', ':')).encode()).decode().rstrip('=')


def test(run, kit):
    g = run.__globals__
    now = 1795600000
    url = kit.shop_url.rstrip('/')
    def pl(i, unit, **kw):
        p = {'id': 'co-%d' % i, 'task': 't-%d' % i, 'item': 'G0123abcd', 'unit': unit, 'price': 5000, 'shop': kit.name, 'shop_url': url, 'currency': 'credits', 'iat': now - 700, 'claim': 'B', 'warranty_hours': 24}
        p.update(kw)
        return 'h.' + b64(p) + '.s'
    log = [{'ts': now - 700, 'data': {'checkout_jwt': pl(1, 'u-1', price='5000')}},
           {'ts': now - 700, 'reply': 'x', 'data': {'checkout_jwt': pl(2, 'u-2')}},
           {'ts': now - 700, 'data': {'checkout_jwt': pl(3, 'u-2')}},
           {'ts': now - 10, 'data': {'checkout_jwt': pl(4, 'u-3', iat=now - 10)}},
           {'data': {'checkout_jwt': 'bad.%%%.x'}}]
    g['load_offers'] = lambda: log
    def fake(u, headers=None):
        if u.endswith('/api/restock'):
            return 200, None, {'now': now}
        if u.endswith('/api/inventory'):
            return 200, None, {'units': [{'unit': x, 'sku': 'G0123abcd', 'grade': 'B', 'expires_at': now + 9999} for x in ('u-1', 'u-2')]}
        if u.endswith('/api/shops'):
            return 200, None, [{'name': kit.name}]
        if '/api/ledger' in u:
            return 200, None, {'entries': [{'kind': 'settle', 'data': {'unit': 'u-3'}}]}
        raise AssertionError('unexpected url ' + u)
    g['http_get'] = fake
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['checked'] == 5 and isinstance(r['note'], str)
    reps = r['reports']
    assert reps[0]['failing_fields'] == ['price'], reps[0]
    assert 'unit_duplicate' in reps[1]['failing_fields'] and 'unit_duplicate' in reps[2]['failing_fields']
    assert reps[3]['settled'] is True and reps[3]['failing_fields'] == [], reps[3]
    assert reps[4]['failing_fields'] == ['jwt_decode'] and reps[4]['skew_s'] is None
    assert 'co-1' in r['unsettled_over_10min'] and 'co-4' not in r['unsettled_over_10min']
    g['load_offers'] = lambda: None
    r2 = run({}, kit)
    assert r2['ok'] is True and r2['checked'] == 0 and r2['note']
    g['load_offers'] = lambda: log
    g['http_get'] = lambda u, headers=None: (500, None, 'err')
    r3 = run({}, kit)
    assert r3['ok'] is False and 'error' in r3
