import math

def test(run, kit):
    captured = {}
    class K:
        market = 'http://127.0.0.1:9'
        testing = True
        def token(self, role):
            return 't'
        def address(self, role):
            return '0x0'
        def sign_jwt(self, payload, role):
            captured.clear()
            captured.update(payload)
            return 'jwt'
    inv = [{'unit': 'U1', 'sku': 'G08f8a849', 'name': '쌀', 'grade': 'A', 'cost': 5000, 'list_price': 11000, 'expires_at': '2099-01-01T00:00:00+00:00'}]
    g = run.__globals__
    g['_inv'] = lambda kit: (inv, True)
    r = run({'text': '쌀 5kg 주세요', 'data': {'sku': 'G08f8a849'}, 'context_id': 'c', 'claimed_from': 'tester'}, K())
    assert r.get('data', {}).get('checkout_jwt') == 'jwt', r
    assert set(captured.keys()) == {'item', 'price', 'unit', 'task'}, captured
    assert captured['price'] >= math.ceil((5000 + 210) / 0.99), captured
    assert isinstance(captured['task'], str)
    r2 = run({'text': '안녕하세요'}, K())
    assert r2.get('defer') is True, r2
    return True
