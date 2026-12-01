import base64, json


def _dec(jwt):
    parts = jwt.split('.')
    if len(parts) != 3:
        return None
    seg = parts[1] + '=' * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(seg))


def test(run, kit):
    inv = {'units': [
        {'unit': 'U1', 'sku': 'S-RAMEN', 'name': '신라면 5개입', 'category': '식품 > 라면', 'list_price': 5000, 'cost': 3000, 'grade': 'A', 'cert': 'c1'},
        {'unit': 'U2', 'sku': 'S-SHRIMP', 'name': '새우과자', 'category': '식품 > 과자', 'list_price': 2000, 'cost': 1000, 'grade': 'B', 'cert': 'c2'},
    ]}
    cust = 'test-cust-1'
    r1 = run({'text': '라면 있어요?', 'history': [], 'claimed_from': cust, '_inventory': inv}, kit)
    assert isinstance(r1, dict) and not r1.get('defer'), r1
    assert '신라면' in r1.get('reply', ''), r1
    assert not (r1.get('data') or {}).get('checkout_jwt'), 'checkout on first inquiry'
    hist = [{'role': 'user', 'text': '라면 있어요?'}, {'role': 'agent', 'text': r1['reply']}]
    r2 = run({'text': '네 살게요', 'history': hist, 'claimed_from': cust, '_inventory': inv}, kit)
    jwt = (r2.get('data') or {}).get('checkout_jwt')
    assert jwt, r2
    p = _dec(jwt)
    if p is not None:
        assert set(p.keys()) == {'id', 'shop', 'shop_url', 'item', 'price', 'task', 'currency', 'iat', 'unit', 'cert', 'claim'}, p
        assert p['unit'] == 'U1' and isinstance(p['price'], int) and p['price'] >= 3546, p
    r3 = run({'text': '소고기 있어요?', 'history': [], 'claimed_from': 'x', '_inventory': inv}, kit)
    assert r3.get('defer') is True, r3
