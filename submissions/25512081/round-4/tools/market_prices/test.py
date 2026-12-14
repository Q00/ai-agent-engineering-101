import httpx

class _R:
    def __init__(self, data):
        self.status_code = 200
        self._d = data
    def json(self):
        return self._d

class _C:
    def __init__(self, *a, **k):
        pass
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def get(self, url, params=None):
        after = (params or {}).get('after', 0)
        if after >= 4:
            return _R([])
        return _R([
            {'seq': 1, 'kind': 'settle', 'data': {'sku': 'A', 'price': 1000}},
            {'seq': 2, 'kind': 'settle', 'data': {'sku': 'A', 'price': 1200}},
            {'seq': 3, 'kind': 'supply', 'data': {'sku': 'A', 'total': 1800, 'qty': 3}},
            {'seq': 4, 'kind': 'join', 'data': {}},
        ])

class _K:
    market = 'http://x'
    name = 'kimauve'
    testing = True

def test(run, kit):
    httpx.Client = _C
    out = run({'skus': ['A'], 'hours': 24}, _K())
    it = out['items'][0]
    assert it['sales'] == 2
    assert it['sale_median'] == 1100
    assert it['supply_median'] == 600
    assert it['floor'] == 819
    out2 = run({}, _K())
    assert out2['items'][0]['sku'] == 'A'
