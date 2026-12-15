import httpx
import json

def test(run, kit):
    calls = []
    bodies = [{'stock': [{'sku': '가', 'count': 3}]}, {'lots': [1, 2]}, [{'text': '본문 그대로', 'nested': {'x': [None, False]}}]]
    original = httpx.get
    class Response:
        def __init__(self, body):
            self.body = body
        def raise_for_status(self):
            pass
        def json(self):
            return self.body
    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return Response(bodies[len(calls) - 1])
    httpx.get = fake_get
    try:
        result = run({}, kit)
    finally:
        httpx.get = original
    base = kit.market.rstrip('/')
    assert len(calls) == 3
    assert calls[0] == (base + '/api/inventory', {'headers': {'Authorization': 'Bearer ' + kit.token('shop')}, 'timeout': 10, 'follow_redirects': False})
    assert calls[1] == (base + '/api/restock', {'timeout': 10, 'follow_redirects': False})
    assert calls[2] == (base + '/api/forum?role=buyer&limit=100', {'timeout': 10, 'follow_redirects': False})
    assert result == {'inventory': bodies[0], 'restock': bodies[1], 'forum': bodies[2]}
