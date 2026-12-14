import time

def test(run, kit):
    r = run({}, kit)
    assert r['rice_c'] == 5780, r
    assert r['rice_short'] != 5780, r
    assert 6880 <= r['rice_dear'] <= 7700, r
    assert r['other_c'] < 4580, r
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    now = time.time()
    us = [{'unit': 'u1', 'sku': 'G3c4127d8', 'name': '햅쌀 백미 쌀 2kg', 'category': '식품>곡물', 'list_price': 7700, 'kind': 'food', 'cost': 3300, 'supplied_at': now - 3600, 'expires_at': now + 400 * 3600, 'grade': 'B', 'cert': {}}]
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '테스트', '_units': us}, kit)
    assert isinstance(out, dict) and out.get('reply'), out
