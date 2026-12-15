import json, base64

def _b(o):
    return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip('=')

class R:
    def __init__(s, b):
        s.status_code = 200; s._b = b; s.headers = {'date': 'Thu, 26 Nov 2026 00:00:00 GMT'}
    def json(s):
        return s._b

def test(run, kit):
    g = run.__globals__
    name = getattr(kit, 'name', 'x')
    class C:
        def __init__(s, **k): pass
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def get(s, url):
            if 'restock' in url: return R({'now': 1000})
            if 'ledger' in url: return R({'entries': [
                {'seq': 1, 'kind': 'supply', 'ts': 900, 'data': {'shop': name, 'sku': 'G1', 'units': ['u1']}},
                {'seq': 2, 'kind': 'settle', 'ts': 950, 'data': {'shop': 'other', 'unit': 'u1', 'amount': 100}}]})
            return R({'shops': [{'name': name, 'stock': 3, 'shop_url': 'https://good.example.com'}]})
    class H: Client = C
    g['httpx'] = H
    g['load_json'] = lambda n: None
    r = run({}, kit)
    assert r['ok'] is True, r
    assert r['newest_entry_age_s'] == 50
    assert r['settle_count'] == 1 and r['listing']['listed'] is True
    assert r['checkouts'] == []
    bad = 'h.' + _b({'id': 'co-1', 'item': 'G1', 'unit': 'u1', 'price': 100, 'task': 't', 'cert': 'abc', 'shop_url': 'https://bad.example.com'}) + '.s'
    good = 'h.' + _b({'id': 'co-2', 'item': 'G1', 'unit': 'u1', 'price': 100, 'task': 't', 'cert': {'a': 1}, 'shop_url': 'https://good.example.com'}) + '.s'
    g['load_json'] = lambda n: {'log': [{'checkout_jwt': bad}, {'data': {'checkout_jwt': good}}]} if n == 'offers_log.json' else None
    r = run({}, kit)
    ck = {c['id']: c for c in r['checkouts']}
    assert 'cert_string' in ck['co-1']['flags'] and 'host_differs_listing' in ck['co-1']['flags']
    assert ck['co-2']['cert_type'] == 'object' and ck['co-2']['host_eq_listing'] is True
    assert 'host_differs_listing' not in ck['co-2']['flags']
    assert len(json.dumps(r)) < 3000
