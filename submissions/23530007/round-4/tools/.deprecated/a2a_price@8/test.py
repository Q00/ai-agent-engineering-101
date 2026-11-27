import time

def test(run, kit):
    pq = run.__globals__['pr_quote']
    now = time.time()
    P = {'price': {'fresh': {'B': 0.76}, 'match_gap': 0.02, 'match_min_margin': 1.10, 'floor_margin': 1.08, 'match': {'Gab7c8b3d': {'B': 0.624, '*': 0.705}}}}
    u = {'unit': 'x', 'sku': 'Gab7c8b3d', 'list_price': 12900, 'cost': 6800, 'grade': 'B', 'kind': 'food', 'expires_at': now + 50 * 3600, 'supplied_at': now}
    q = pq(u, {'Gab7c8b3d': 96}, 0, P, now)
    assert q['price'] <= 12900 * 0.624 and q['price'] >= q['floor'], q
    q2 = pq(dict(u, cost=3700), {'Gab7c8b3d': 96}, 0, P, now)
    assert q2['price'] <= 12900 * 0.604 + 10, q2
    q3 = pq(dict(u, cost=8728), {'Gab7c8b3d': 96}, 0, P, now)
    assert q3['price'] == q3['floor'], q3
    sa = {}
    exec(open('tools/shop_a2a/logic.py').read(), sa)
    units = [{'unit': 'r1', 'sku': 'G0467ce40', 'name': '햅쌀 5kg', 'category': '쌀', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'grade': 'A', 'expires_at': now + 600 * 3600, 'supplied_at': now, 'cert': {}}]
    r = sa['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '점검손님', '_units': units, '_shelf': {'G0467ce40': 720}}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
    return True
