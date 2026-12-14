import math

def test(run, kit):
    g = run.__globals__
    captured = {}
    class K:
        market = 'http://127.0.0.1:9'
        name = 'kimauve'
        def token(self, role):
            return 'x'
        def sign_jwt(self, payload, role):
            captured['payload'] = payload
            return 'jwt.test'
    units = [{'unit': 'u-aaa111', 'sku': 'G08f8a849', 'name': '쌀 5kg', 'grade': 'A', 'cost': 5000, 'list_price': 9000, 'expires_at': '2099-01-01T00:00:00Z'}]
    g['_inv'] = lambda k: (units, True)
    r = run({'text': '쌀 주세요', 'data': {'sku': 'G08f8a849'}, 'claimed_from': 'nobody-x'}, K())
    assert r.get('data', {}).get('checkout_jwt') == 'jwt.test'
    assert set(captured['payload'].keys()) == {'item', 'price', 'unit', 'task'}
    assert captured['payload']['price'] >= math.ceil((5000 + 210) / 0.99)
    assert captured['payload']['unit'] == 'u-aaa111'
    units[0] = dict(units[0], unit='u-fd8d01d60c26')
    r2 = run({'text': '쌀', 'data': {'sku': 'G08f8a849'}, 'claimed_from': 'nobody-x'}, K())
    assert 'data' not in r2
    g['_inv'] = lambda k: ([], False)
    r4 = run({'text': '쌀', 'data': {'sku': 'G08f8a849'}, 'claimed_from': 'nobody-x'}, K())
    assert r4.get('defer') is True
    r3 = run({'text': '없음'}, K())
    assert r3.get('defer') is True
    return True
