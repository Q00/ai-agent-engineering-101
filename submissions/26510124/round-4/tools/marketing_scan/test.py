import httpx
import json

def test(run, kit):
    original = httpx.get
    base = kit.market.rstrip('/')
    class Response:
        def __init__(self, body):
            self.body = body
        def raise_for_status(self):
            pass
        def json(self):
            return self.body
    def exercise(args, shop_body, suffix):
        calls = []
        bodies = [{'stock': [{'sku': '가', 'count': 3}]}, {'lots': [1, 2]}, [{'text': '본문 그대로', 'nested': {'x': [None, False]}}], shop_body]
        def fake_get(url, **kwargs):
            calls.append((url, kwargs))
            assert len(calls) <= 4
            return Response(bodies[len(calls) - 1])
        httpx.get = fake_get
        try:
            result = run(args, kit)
        finally:
            httpx.get = original
        common = {'timeout': 10, 'follow_redirects': False}
        assert calls == [
            (base + '/api/inventory', {'headers': {'Authorization': 'Bearer ' + kit.token('shop')}, 'timeout': 10, 'follow_redirects': False}),
            (base + '/api/restock', common),
            (base + '/api/forum?role=buyer&limit=100', common),
            (base + '/api/forum?role=shop&limit=100' + suffix, common),
        ]
        assert result == {'inventory': bodies[0], 'restock': bodies[1], 'forum': bodies[2], 'shop_forum': bodies[3]}
    exercise({}, [], '')
    exercise({'shop_since': 123}, [{'id': 124, 'text': '원문', 'nested': [False, None]}], '&since=123')
    exercise({'shop_since': 0}, [], '')
    exercise({'shop_since': True}, [], '')
