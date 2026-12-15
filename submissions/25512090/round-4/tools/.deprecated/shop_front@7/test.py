class _K:
    market = 'http://127.0.0.1:9'
    name = 'jaehoonang'
    shop_url = 'https://example.invalid/'
    testing = True
    def token(self, role):
        return 'x'
    def sign_jwt(self, payload, role):
        return 'jwt'
    def address(self, role):
        return '0x0'

def test(run, kit):
    k = _K()
    r1 = run({'text': '재고 뭐 있어요?', 'data': {}}, k)
    assert isinstance(r1, dict) and isinstance(r1.get('reply'), str)
    r2 = run({'text': '', 'data': {'checkout_id': 'co-x', 'receipt': {'shop': 'x'}}}, k)
    assert isinstance(r2, dict)
    assert r2.get('state') != 'completed'
    r3 = run({'text': '룸마이룸 가방 주세요', 'data': {}}, k)
    assert isinstance(r3, dict) and isinstance(r3.get('reply'), str)
    return True
