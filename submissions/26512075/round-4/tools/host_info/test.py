import logic

def test(run, kit):
    calls = []
    class Response:
        status_code = 200
        text = ''
        def json(self): return {'ok': True}
    class Client:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def get(self, url):
            calls.append(url)
            return Response()
    old = logic.httpx.Client
    logic.httpx.Client = Client
    try:
        result = run({}, kit)
        assert len(calls) == 3
        assert all(url.startswith(kit.shop_url.rstrip('/') + '/') for url in calls)
        assert result['/r4-checkout/1']['status'] == 200
    finally:
        logic.httpx.Client = old
