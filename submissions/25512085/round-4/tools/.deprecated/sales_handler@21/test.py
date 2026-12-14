import time
class Resp:
    def raise_for_status(self): pass
    def json(self): return {'units': [{'unit': 'u1', 'sku': 'G02f9f99c', 'name': '한상궁김치 총각김치', 'grade': 'B', 'cost': 8109, 'expires_at': time.time() + 9999, 'cert': {}}]}
class K:
    market = 'https://market.ourolabs.ai'
    name = '온종일마트'
    shop_url = 'x'
    testing = True
    def token(self, r): return 't'
    def sign_jwt(self, p, r): return 'jwt-test'
def test(run, kit):
    g = run.__globals__
    old_get = g['httpx'].get
    g['httpx'].get = lambda *a, **k: Resp()
    try:
        res = run({'text': '한상궁김치 총각김치 결제서 부탁해요'}, kit)
        assert res['state'] == 'completed'
        assert res['data']['sku'] == 'G02f9f99c'
    finally:
        g['httpx'].get = old_get
