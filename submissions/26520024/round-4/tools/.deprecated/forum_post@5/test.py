class R:
    def __init__(self, code, body):
        self.status_code = code
        self._b = body
        self.headers = {}
        self.text = str(body)
    def json(self):
        return self._b


NOW = 1795655000


def test(run, kit):
    g = run.__globals__
    old = {k: g[k] for k in ('httpx', 'load_prices', 'load_state', 'save_state')}
    inv = {'units': [
        {'sku': 'S1', 'unit': 'u1', 'grade': 'C', 'name': '꼬불이 콩나물 1kg', 'category': '채소', 'list_price': 4900, 'expires_at': NOW + 20000},
        {'sku': 'S1', 'unit': 'u2', 'grade': 'A', 'name': '꼬불이 콩나물 1kg', 'category': '채소', 'list_price': 4900, 'expires_at': NOW + 90000},
        {'sku': 'S2', 'unit': 'u3', 'grade': 'B', 'name': '시금치 300g', 'category': '채소', 'list_price': 3000},
        {'sku': 'S3', 'unit': 'u4', 'grade': 'B', 'name': '주방 세제 1L', 'category': '생활용품', 'list_price': 5000},
        {'sku': 'S4', 'unit': 'u5', 'grade': 'A', 'name': '두부 300g', 'category': '두부', 'list_price': 3000, 'expires_at': NOW + 1800}]}
    prices = {'S1': {'u1': 2370, 'u2': 2814}, 'S2': {'u3': 1500}, 'S3': {'u4': 4000}, 'S4': {'u5': 2000}}
    calls = {'post': 0}
    box = {'state': {}, 'saved': None}

    class H:
        @staticmethod
        def get(url, **kw):
            if url.endswith('/api/restock'):
                return R(200, {'now': NOW})
            if url.endswith('/api/inventory'):
                return R(200, inv)
            if url.endswith('/api/forum'):
                return R(200, {'posts': []})
            return R(404, {})
        @staticmethod
        def post(url, **kw):
            calls['post'] += 1
            return R(201, {'id': 'p1'})

    def save(s):
        box['saved'] = s
        return True

    try:
        g['httpx'] = H
        g['load_prices'] = lambda: prices
        g['load_state'] = lambda: box['state']
        g['save_state'] = save
        r = run({'dry_run': True}, kit)
        assert r['ok'] and r['posted'] is False, r
        assert calls['post'] == 0 and box['saved'] is None
        t = r['text']
        assert 'C 2370' in t and 'A 2814' not in t and ' A ' not in t.split('세제')[0], t
        units = {e['unit'] for e in r['items']}
        assert 'u1' in units and 'u2' not in units
        assert 'u3' not in units, 'food without expiry must be excluded'
        assert 'u4' in units, 'goods without expiry may stay'
        assert 'u5' not in units, 'under 1 h left must be skipped'
        assert len(t) <= 240
        r2 = run({}, kit)
        assert r2['ok'] and r2['posted'] and r2['post_id'] == 'p1' and r2['confirmed'], r2
        assert calls['post'] == 1 and box['saved']['last_text'] == t
        box['state'] = {'last_text': t, 'last_post_at': NOW - 10000}
        r3 = run({}, kit)
        assert r3['ok'] is False and 'same' in r3['error'], r3
        assert calls['post'] == 1
        box['state'] = {'last_text': 'x', 'last_post_at': NOW - 100}
        r4 = run({}, kit)
        assert r4['ok'] is False and 'wait' in r4['error'], r4
        assert calls['post'] == 1
    finally:
        g.update(old)
