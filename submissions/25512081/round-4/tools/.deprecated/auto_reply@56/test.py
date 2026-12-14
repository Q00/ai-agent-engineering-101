def test(run, kit):
    cap = {}
    class F:
        market = kit.market
        name = 'k'
        testing = True
        def token(self, role):
            return 't'
        def sign_jwt(self, p, role):
            cap['p'] = p
            return 'jwt'
    u = {'sku': 'G08f8a849', 'unit': 'u1', 'name': '새청무쌀 5kg', 'grade': 'A', 'cost': 2000, 'list_price': 12000, 'expires_at': 9999999999}
    r = run({'text': '쌀 5kg 주세요', '_units': [u], '_prices': {'A': 0.9, 'B': 0.8, 'C': 0.6, 'override': {}}, '_buyers': {}, '_referrals': {}}, F())
    assert set(cap['p'].keys()) == {'item', 'price', 'unit', 'task'}
    assert r['data']['checkouts'][0]['price'] >= 2210
    return True
