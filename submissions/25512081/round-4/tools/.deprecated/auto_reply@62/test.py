class _K:
    testing = True
    market = 'http://127.0.0.1:9'
    name = 'kimauve'
    shop_url = 'http://127.0.0.1:9'
    def token(self, role):
        return 'x'
    def address(self, role):
        return '0x0'
    def sign_jwt(self, payload, role):
        assert set(payload) == {'item', 'price', 'unit', 'task'}
        return 'jwt.test'
    def sign(self, obj, role):
        return 'sig'
    def canon(self, obj):
        return b''
    def pay(self, *a, **k):
        return '0x' + '0' * 64

def test(run, kit):
    r = run({'text': '재고 없는 것 G00000000 어떻게요'}, _K())
    assert 'reply' in r and r.get('state') == 'completed'
    d = run({'text': '안녕하세요'}, _K())
    assert d.get('defer') is True
    return True
