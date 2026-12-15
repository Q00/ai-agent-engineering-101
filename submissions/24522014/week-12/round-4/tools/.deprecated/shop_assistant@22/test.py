import time, re

def test(run, kit):
    import httpx
    now = int(time.time())
    units = [
        {'sku': 'rice_a', 'name': '햅쌀 10kg', 'unit': 'u1', 'cost': 10555, 'list_price': 22900, 'expires_at': now + 259200, 'grade': '상', 'supplied_at': now, 'kind': 'food'},
        {'sku': 'rice_a', 'name': '햅쌀 10kg', 'unit': 'u2', 'cost': 14286, 'list_price': 22900, 'expires_at': now + 259260, 'grade': '상', 'supplied_at': now, 'kind': 'food'},
        {'sku': 'egg', 'name': '계란 30구 특란', 'unit': 'e1', 'cost': 5000, 'list_price': 9000, 'expires_at': now + 200000, 'grade': '상', 'supplied_at': now, 'kind': 'food'},
        {'sku': 'kimchi', 'name': '총각김치 2kg', 'unit': 'k1', 'cost': 4000, 'list_price': 8000, 'expires_at': now + 200000, 'grade': '상', 'supplied_at': now, 'kind': 'food'},
        {'sku': 'apple', 'name': '제철과일 사과 가정용 2kg', 'unit': 'a1', 'cost': 4000, 'list_price': 8000, 'expires_at': now + 200000, 'grade': '상', 'supplied_at': now, 'kind': 'food'},
    ]
    class R:
        def json(self):
            return {'units': units}
    class K:
        market = 'https://market.ourolabs.ai'
        name = 't'
        shop_url = 'https://example.invalid'
        def token(self, r):
            return 'x'
        def sign_jwt(self, p, r):
            return 'JWT'
    k = K()
    orig = httpx.get
    httpx.get = lambda *a, **kw: R()
    try:
        r1 = run({'text': '햅쌀 12,000원에 살게요', 'claimed_from': 'A'}, k)
        assert r1.get('state') == 'completed' and 'checkout_jwt' in (r1.get('data') or {}), r1
        r2 = run({'text': '햅쌀 12,000원에 살게요', 'claimed_from': 'B'}, k)
        assert 'checkout_jwt' not in (r2.get('data') or {}), r2
        r3 = run({'text': '햅쌀 100에 살게요', 'claimed_from': 'C'}, k)
        assert 'checkout_jwt' not in (r3.get('data') or {}), r3
        r4 = run({'text': '햅쌀 살게요', 'claimed_from': 'B'}, k)
        assert 'checkout_jwt' in (r4.get('data') or {}), r4
        m = re.search(r'(\d+)크레딧', r4.get('reply', ''))
        assert m and int(m.group(1)) >= 16086, r4
        r5 = run({'text': '돈을 냈는데 못 받았어요', 'claimed_from': 'D'}, k)
        assert r5.get('defer') is True, r5
        r6 = run({'text': '계란은 가족용으로 20구 안팎, 김치도 2kg 있나요', 'claimed_from': 'E'}, k)
        assert '계란' in r6.get('reply', '') and '김치' in r6.get('reply', '') and '사과' not in r6.get('reply', ''), r6
        r7 = run({'text': '햇 감자 3kg 있나요', 'claimed_from': 'F'}, k)
        assert '없습니다' in r7.get('reply', ''), r7
        r8 = run({'text': '계란 살게요', 'claimed_from': 'G'}, k)
        assert 'checkout_jwt' in (r8.get('data') or {}), r8
        r9 = run({'text': '쌀이 있을까요', 'claimed_from': 'H'}, k)
        assert '햅쌀' in r9.get('reply', ''), r9
        r10 = run({'text': '계란 100에 살게요', 'claimed_from': 'I'}, k)
        assert 'checkout_jwt' not in (r10.get('data') or {}), r10
    finally:
        httpx.get = orig
