import time

def test(run, kit):
    g = run.__globals__; real = list(g['SPEC'])
    assert [x[0] for x in real] == ['G0667d440', 'Ge7c7a1f6'] and all(x[0] != 'G2d703bf8' for x in real), real
    g['SPEC'] = [real[0], ('G2d703bf8', 'test item', 14000, 2, 4), real[1]]   # the logic is checked with a second small item
    try:
        return _body(run, kit)
    finally:
        g['SPEC'] = real

def _body(run, kit):
    MA = '0x00000000000000000000000000000000000000aa'
    CW = 10 ** 15
    NOW = 1796200000
    M, B, K = 'G0667d440', 'G2d703bf8', 'Ge7c7a1f6'
    FOOD = {'sku': 'Grice', 'unit': 'u-r', 'kind': 'food'}
    class R:
        def __init__(s, code, j): s.status_code, s._j = code, j
        def json(s): return s._j
    def quote(sku, grade='B', cost=10000, total=None, to=MA, kind='goods'):
        total = cost if total is None else total
        return R(402, {'quote': 'q-%s-%s-%d' % (sku, grade, cost), 'units': [{'unit': 'u-' + sku, 'sku': sku, 'kind': kind, 'grade': grade, 'cost': cost}],
                       'total': total, 'pay': {'to': to, 'wei': str(total * CW), 'data': '0x'}})
    class H:
        def __init__(s, quotes, inv=(FOOD,), open_=True, final=200, inv_code=200):
            s.q = {k: list(v) for k, v in quotes.items()}; s.inv, s.open, s.final, s.inv_code, s.posts, s.gets = list(inv), open_, final, inv_code, [], []
        def get(s, url, **kw):
            s.gets.append(url)
            if url.endswith('/api/inventory'): return R(s.inv_code, {'units': s.inv} if s.inv_code == 200 else {'error': 'x'})
            if url.endswith('/api/restock'): return R(200, {'open': s.open, 'closes_at': time.time() + 150, 'opens_at': 123})
            if url.endswith('/api/chain'): return R(200, {'market_address': MA.upper().replace('0X', '0x'), 'credit_wei': CW})
            raise AssertionError(url)
        def post(s, url, json=None, **kw):
            s.posts.append(json)
            if 'tx_hash' in (json or {}): return R(s.final, {'ok': True})
            l = s.q.get(json.get('sku')) or []
            return l.pop(0) if l else R(500, {})
    paid = []
    def pay(to, wei, data, role='shop'):
        paid.append(wei // CW); return '0xtx%d' % len(paid)
    def go(h, rec=None, now=NOW):
        a = {'test_http': h, 'test_pay': pay, 'test_rec': rec or {}, 'test_now': now}
        return run(a, kit), a.get('test_saved')
    unit = lambda s: {'sku': s, 'unit': 'u-' + s, 'kind': 'goods'}
    # everything in stock: no restock call at all
    h = H({}, inv=[FOOD, unit(M), unit(B), unit(B), unit(K), unit(K)])
    r, _ = go(h)
    assert r['status'] == 'nothing_to_buy' and set(r['items'].values()) == {'in_stock'} and not any(g.endswith('/api/restock') for g in h.gets), r
    r, _ = go(H({}, open_=False))
    assert r['status'] == 'closed' and not paid, r
    # first buys: mattress 1, bleach 2 (one C skipped, one over cost), kleenex 2
    h = H({M: [quote(M, 'A', 196610, 197452)], B: [quote(B, 'C', 9000), quote(B, 'B', 15000), quote(B, 'B', 11000), quote(B, 'A', 11500)],
           K: [quote(K, 'A', 15500), quote(K, 'B', 15600)]})
    r, s1 = go(h)
    assert r['status'] == 'done' and r['items'][M]['bought'] == 1 and r['items'][B]['bought'] == 2 and r['items'][K]['bought'] == 1, r
    assert 'grade_C' in r['items'][B]['skipped'] and 'cost 15000' in r['items'][B]['skipped'] and 'call_cap' in r['items'][K]['skipped'], r
    assert paid == [197452, 11000, 11500, 15500] and r['spent'] == sum(paid) <= 250000, (paid, r)
    assert len(s1[M]['buys']) == 1 and len(s1[B]['buys']) == 2 and len(s1[K]['buys']) == 1, s1
    paid.clear()
    # mattress sold, kleenex 1 left: buy 1 mattress (2nd of the day) and 1 kleenex; v5: a B mattress is skipped, A bought
    r, s2 = go(H({M: [quote(M, 'B', 180000, 181000), quote(M, 'A', 210000, 211000)], K: [quote(K, 'B', 15400)]}, inv=[FOOD, unit(B), unit(B), unit(K)]), rec=s1, now=NOW + 3600)
    assert r['items'][M]['bought'] == 1 and r['items'][K]['bought'] == 1 and r['items'][B] == 'in_stock' and paid == [211000, 15400], (r, paid)
    assert 'grade_B_A_only' in r['items'][M]['skipped'] and s2[M]['buys'][-1]['grade'] == 'A', r
    paid.clear()
    # mattress sold again the same day: day cap 2 reached
    r, _ = go(H({M: [quote(M)]}, inv=[FOOD, unit(B), unit(B), unit(K), unit(K)]), rec=s2, now=NOW + 7200)
    assert r['status'] == 'nothing_to_buy' and r['items'][M] == 'day_cap' and not paid, r
    # the next day it may buy again
    r, _ = go(H({M: [quote(M, 'A', 200000)]}, inv=[FOOD, unit(B), unit(B), unit(K), unit(K)]), rec=s2, now=NOW + 90000)
    assert r['items'][M]['bought'] == 1 and paid == [200000], (r, paid)
    paid.clear()
    # old v2 record (mattress at the top level) counts toward the mattress day cap
    old = {'bought': {'unit': 'u-46', 'cost': 196610, 'grade': 'A', 'at': NOW - 600}, 'history': [{'unit': 'u-45', 'at': NOW - 1200}]}
    r, s3 = go(H({M: [quote(M)]}, inv=[FOOD, unit(B), unit(B), unit(K), unit(K)]), rec=old)
    assert r['items'][M] == 'day_cap' and not paid and len(s3 or {'x': 1}) >= 1, r
    # inventory unreadable or empty: never buy
    for hh in (H({M: [quote(M)]}, inv_code=500), H({M: [quote(M)]}, inv=[])):
        r, _ = go(hh)
        assert r['status'] == 'inventory_unreadable' and not paid, r
    # paid but supply failed: stopped for good
    r, s4 = go(H({M: [quote(M, 'A', 200000)]}, final=500))
    assert r['status'] == 'stopped' and len(paid) == 1 and s4['stopped']['sku'] == M, (r, paid)
    paid.clear()
    r, _ = go(H({B: [quote(B)]}), rec=s4)
    assert r['status'] == 'stopped' and not paid, r
    # v6 round end: no mattress from 12-09 10:00; kleenex until 12-14 00:00; nothing from 12-14 18:00
    r, _ = go(H({M: [quote(M, 'A', 200000)], K: [quote(K, 'B', 15400)]}, inv=[FOOD, unit(B), unit(B), unit(K)]), now=1796778000)
    assert r['items'][M] == 'round_end_stop' and r['items'][K]['bought'] == 1 and paid == [15400], (r, paid)
    paid.clear()
    h = H({M: [quote(M, 'A', 200000)], K: [quote(K, 'B', 15400)]}, inv=[FOOD, unit(B), unit(B)])
    r, _ = go(h, now=1797174000)
    assert r['status'] == 'nothing_to_buy' and r['items'][M] == r['items'][K] == 'round_end_stop' and not paid and not any(g.endswith('/api/restock') for g in h.gets), r
    r, _ = go(H({B: [quote(B)]}, inv=[FOOD]), now=1797174000 - 1)
    assert r['items'][B]['bought'] >= 1 and r['items'][M] == 'round_end_stop', r
    paid.clear()
    r, _ = go(H({B: [quote(B)]}, inv=[FOOD]), now=1797238800)
    assert r['status'] == 'nothing_to_buy' and set(r['items'].values()) == {'round_end_stop'} and not paid, r
    return 'ok'
