import httpx

class _R:
    def __init__(self, d, code=200):
        self.status_code = code
        self._d = d
    def json(self):
        return self._d

class _C:
    def __init__(self, *a, **k):
        pass
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def get(self, url, **k):
        return _R([{'name': 'FooShop', 'url': 'http://foo.example'}])
    def post(self, url, json=None, **k):
        return _R({'result': {'kind': 'message', 'role': 'agent', 'parts': [{'kind': 'text', 'text': 'price 1000'}, {'kind': 'data', 'data': {'price': 1000}}]}})

class _K:
    market = 'http://x'
    testing = True

def test(run, kit):
    httpx.Client = _C
    o = run({'name': 'foo', 'text': 'hi'}, _K())
    assert o['found'] and o['reply'] == 'price 1000'
    assert o['data'][0]['price'] == 1000
    assert run({'name': 'zzz', 'text': 'hi'}, _K())['found'] is False
