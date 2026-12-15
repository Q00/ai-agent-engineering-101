import time
def test(run, kit):
    now = time.time()
    def mk(i, s, n, c, lp, h):
        return {'unit': 'u%d' % i, 'sku': s, 'name': n, 'category': c, 'list_price': lp, 'kind': 'food', 'cost': lp // 2, 'supplied_at': now - 3600, 'expires_at': now + h * 3600, 'grade': 'A', 'cert': {}}
    U = [mk(1, 'G40404040', '특란 40구', '우유/계란', 16000, 90), mk(2, 'G20202020', '특란 20구', '우유/계란', 9000, 95), mk(3, 'G33333333', '햅쌀 5kg', '쌀/잡곡', 20000, 700)]
    def first(r):
        d = r.get('data') or {}
        return d.get('sku') or ((d.get('checkouts') or [{}])[0] or {}).get('sku')
    base = {'_units': U, '_shelf': {}}
    r0 = run(dict(base, text='계란 주세요', claimed_from='시험손님0'), kit)
    rs = run(dict(base, text='계란 주세요', claimed_from='시험손님1', _pe={'pack': 'small', 'who': {'age': 67, 'household': '1인'}}), kit)
    rl = run(dict(base, text='계란 주세요', claimed_from='시험손님2', _pe={'pack': 'large'}), kit)
    assert first(rs) == 'G20202020', (rs.get('reply'), first(rs))
    assert first(rl) == 'G40404040', (rl.get('reply'), first(rl))
    assert first(r0) is not None and '67' not in rs['reply'] and '1인' not in rs['reply']
    rr = run(dict(base, text='추천해 주세요', claimed_from='시험손님3', _pe={'pack': 'normal', 'suggest': ['G33333333']}), kit)
    assert '많이 찾으시는 것: 햅쌀 5kg' in rr['reply'], rr['reply']
    rq = run(dict(base, text='쌀 있나요?', claimed_from='시험손님4'), kit)
    assert first(rq) == 'G33333333', rq
