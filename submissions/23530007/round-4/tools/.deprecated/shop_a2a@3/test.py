import time
class K:
    testing = True
    market = 'https://market.ourolabs.ai'
    name = 'yms979'
    shop_url = 'https://x'
    def token(self, r): return 't'
    def sign_jwt(self, p, r): return 'jwt'

def U(i, sku, name, cat, lp, cost):
    return {'unit': i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost,
            'expires_at': time.time() + 86400 * 30, 'grade': 'A', 'cert': {}}

def test(run, kit):
    k = K()
    inv = {'units': [U('u1', 'Gw1', '생수 2L', '생수·음료', 3000, 1200), U('u2', 'Gm1', '우유 1L', '우유·계란', 20000, 8000)]}
    r = run({'text': '쌀 5kg (SKU G0467ce40)이나 비슷한 쌀 있나요', 'claimed_from': 'a', '_inv': inv}, k)
    assert r['state'] == 'input_required' and 'data' not in r, r
    r = run({'text': '예산은 4천 원쯤', 'claimed_from': 'b', '_inv': inv}, k)
    assert r['data']['price'] <= 4000, r