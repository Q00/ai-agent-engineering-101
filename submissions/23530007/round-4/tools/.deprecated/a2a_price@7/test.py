import time

def test(run, kit):
    ns = {}
    exec(open('tools/a2a_price/logic.py').read(), ns) if False else None
    g = run.__globals__
    now = time.time()
    P = {'price': {'long_life': {'d14': 0.96}, 'match': {'G53c53244': {'*': 0.778}}, 'match_gap': 0.02, 'match_min_margin': 1.1}}
    u = {'unit': 'u1', 'sku': 'G53c53244', 'list_price': 10000, 'cost': 3000, 'grade': 'C', 'kind': 'food', 'expires_at': now + 20 * 86400}
    q = g['pr_quote'](u, {'G53c53244': 720}, 0, P, now)
    assert q['price'] <= 7580, q
    assert q['match'] == 0.778, q
    u2 = dict(u, sku='Gzz', grade='A')
    assert g['pr_quote'](u2, {'Gzz': 720}, 0, P, now)['match'] is None
    sa = {}
    exec(open('tools/shop_a2a/logic.py').read(), sa)
    fu = [{'unit': 'r1', 'sku': 'G0467ce40', 'name': '햅쌀 5kg', 'category': '쌀', 'list_price': 22900, 'kind': 'food', 'cost': 9000, 'grade': 'A', 'expires_at': now + 30 * 86400, 'cert': {}}]
    r = sa['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '점검손님', '_units': fu, '_shelf': {'G0467ce40': 720}}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
    assert 'G0467ce40' in str(r), r
