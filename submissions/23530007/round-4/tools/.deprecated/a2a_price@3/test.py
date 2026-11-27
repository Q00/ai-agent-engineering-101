import time, json


def test(run, kit):
    r = run({}, kit)
    assert r['ok'], r
    ns = {}
    exec(open('tools/shop_a2a/logic.py').read(), ns)
    now = time.time()
    u = [{'unit': 'u1', 'sku': 'G1', 'name': '2026년 햅쌀 5kg', 'category': '식품>곡물', 'list_price': 20000,
          'kind': 'food', 'cost': 9000, 'supplied_at': now - 30 * 3600, 'expires_at': now + 20 * 86400,
          'grade': 'A', 'cert': {'grade': 'A'}}]
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '점검손님', '_units': u,
                     '_shelf': {'G1': 720}}, kit)
    assert out.get('state') == 'completed' and out.get('data'), out
    assert 'checkout' in json.dumps(out.get('data'), ensure_ascii=False), out
