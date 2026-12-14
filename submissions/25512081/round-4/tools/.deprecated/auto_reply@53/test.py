import json, base64, time

def _payload(jwt):
    part = jwt.split('.')[1]
    part += '=' * (-len(part) % 4)
    return json.loads(base64.urlsafe_b64decode(part.encode()).decode())

def test(run, kit):
    now = time.time()
    units = [
        {'unit': 'u1', 'sku': 'Ge7c7a1f6', 'name': '크리넥스 3겹 24롤', 'grade': 'A', 'cost': 3000, 'list_price': 5000, 'expires_at': 0, 'cert': {'grade': None, 'sig': 'x'}},
        {'unit': 'u2', 'sku': 'G08f8a849', 'name': '새청무쌀 5kg', 'grade': 'A', 'cost': 9000, 'list_price': 15000, 'expires_at': now + 3000 * 3600, 'cert': {'grade': None}},
        {'unit': 'u3', 'sku': 'G0746760c', 'name': '둥굴레차 티백', 'grade': 'B', 'cost': 1800, 'list_price': 3000, 'expires_at': now + 3000 * 3600},
        {'unit': 'u4', 'sku': 'G00b8acf0', 'name': '생수 2L', 'grade': 'B', 'cost': 1500, 'list_price': 3000, 'expires_at': now + 3000 * 3600},
    ]
    pr = {'override': {'Ge7c7a1f6': 2000}}
    r = run({'text': '휴지 있어요?', 'data': {}, 'context_id': 'c1', 'claimed_from': 'x', '_units': units, '_prices': pr, '_buyers': {}}, kit)
    cos = r['data']['checkouts']
    assert len(cos) == 1 and cos[0]['item'] == 'Ge7c7a1f6'
    assert cos[0]['price'] >= 3334
    p = _payload(cos[0]['checkout_jwt'])
    for k in ('cert', 'claim', 'grade_source', 'warranty_hours'):
        assert k not in p, k
    for k in ('id', 'shop', 'shop_url', 'item', 'price', 'unit', 'grade', 'iat', 'currency', 'task'):
        assert k in p, k
    r2 = run({'text': '쌀 둥굴레차 생수 크리넥스 다 주세요', 'data': {}, 'context_id': 'c2', 'claimed_from': 'y', '_units': units, '_prices': pr, '_buyers': {}}, kit)
    assert len(r2['data']['checkouts']) <= 3
    r3 = run({'text': '세탁세제 있나요?', 'data': {}, 'context_id': 'c3', 'claimed_from': 'z', '_units': units, '_prices': pr, '_buyers': {}}, kit)
    assert 'checkouts' not in (r3.get('data') or {})
