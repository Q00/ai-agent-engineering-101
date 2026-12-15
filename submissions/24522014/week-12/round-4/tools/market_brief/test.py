import json


def test(run, kit):
    N = 1796200000.0
    me = kit.name
    REST = {'opens_at': N + 600, 'closes_at': N + 780}
    def unit(i, sku, name, kind='food', grade='B', exp=30, sup=5, cat='식품>쌀/잡곡>쌀'):
        return {'unit': 'u-%s-%d' % (sku, i), 'sku': sku, 'name': name, 'kind': kind, 'grade': grade, 'category': cat, 'cost': 1000,
                'expires_at': (N + exp * 3600) if exp else None, 'supplied_at': N - sup * 3600, 'cert': {'sig': 'x' * 300}}
    U = [unit(1, 'Grice', '독도사랑 새청무 쌀 5kg', exp=50), unit(2, 'Grice', '독도사랑 새청무 쌀 5kg', grade='C', exp=40),
         unit(3, 'Gkim', '총각김치 2kg', exp=10, sup=60, cat='식품>김치/반찬/즉석요리>김치'),
         unit(4, 'Gcur', '지나송 암막커튼 540x230cm', kind='goods', grade='C', exp=None, cat='가구/침구>침구/홈데코>커튼/러그/쿠션/덮개')]
    INV = {'balance': 2352802, 'storage_due_with_next_lot': 768, 'restock': {'open': False, **REST}, 'units': U}
    V = {'weekday': '수요일', 'part': '낮', 'weather': '맑음', 'market_day': True, 'wanting_to_come': 66, 'in_town': [
        {'name': 'a-1', 'thinking': '쌀이 떨어질 때가 됐네.', 'feeling': '잘 샀네', 'feeling_good': True, 'feeling_about': me, 'feeling_at': N - 600},
        {'name': 'b-2', 'thinking': '세탁세제가 떨어졌고 쌀도 사야지.', 'feeling': '찜찜하네', 'feeling_good': False, 'feeling_about': me, 'feeling_at': N - 300},
        {'name': 'c-3', 'thinking': '바람이 쌀쌀하네, 치약만 사자.', 'feeling': '든든하네', 'feeling_good': True, 'feeling_about': 'other-shop', 'feeling_at': N - 100},
        {'name': 'd-4', 'thinking': '빨래 세제도 사야겠다.', 'feeling': '괜찮네', 'feeling_good': True, 'feeling_about': 'other-shop', 'feeling_at': N - 50},
        {'name': 'e-5', 'lives_in': '산밑'}]}
    base = {'test_inv': INV, 'test_rest': REST, 'test_now': N, 'test_village': V, 'test_vw': {}}
    # the todo list keeps the v5 rules
    x = run(dict(base, test_last=900, test_review=900), kit)
    assert x['todo'][0].startswith('forum_post') and x['todo'][1].startswith('market_review'), x['todo']
    x = run(dict(base, test_last=N, test_review=N, test_improve=N - 3 * 3600), kit)
    assert x['todo'][0].startswith('improve_log') and '3시간' in x['todo'][0], x['todo']
    x = run(dict(base, test_last=N, test_review=N, test_improve=N), kit)
    assert not any(s.startswith('improve_log') for s in x['todo']), x['todo']
    x = run(dict(base, test_last=N, test_review=N, test_improve=N, test_prices_at=N - 7200), kit)
    assert any(s.startswith('sales_ledger') and '120분' in s for s in x['todo']), x['todo']
    x = run(dict(base, test_last=N, test_review=N, test_improve=N, test_prices_at=N), kit)
    assert not any(s.startswith('sales_ledger') for s in x['todo']), x['todo']
    op = run(dict(base, test_now=N + 650, test_last=N, test_review=N, test_improve=N, test_prices_at=N), kit)
    assert op['restock']['open_now'] and op['todo'][0].startswith('trial_goods 다음 restock_batch') and op['restock']['seconds_left'] == 130, op
    # compact stock: no raw units or certificates; one line per SKU, food by soonest expiry first, goods last
    a = dict(base)
    x = run(a, kit)
    assert 'inventory' not in x and 'restock_raw' not in x and 'sig' not in json.dumps(x, ensure_ascii=False), x
    assert x['balance'] == 2352802 and x['storage_due_with_next_lot'] == 768 and x['stock_total'] == {'units': 4, 'skus': 3, 'food_units': 3}, x
    assert x['stock'][0].startswith('Gkim 총각김치 2kg 1개 B1 10시간') and x['stock'][1].startswith('Grice 독도사랑 새청무 쌀 5kg 2개 B1C1 40시간') and x['stock'][2].startswith('Gcur'), x['stock']
    assert x['tune_candidates'] == ['Gkim', 'Grice'], x['tune_candidates']
    # village: needs of the last hour with our stock, feelings of 6 h about us, '쌀쌀' (chilly) is not rice
    v = x['village']
    assert v['now'] == '수요일 낮 맑음, 장날, 오고 싶은 집 66' and v['customers_1h'] == 4, v
    assert v['needs_1h'][0] == '세탁세제 2명(우리 재고 없음)' and '쌀 2명(우리 1종 2개)' in v['needs_1h'] and '치약·칫솔 1명(우리 재고 없음)' in v['needs_1h'], v['needs_1h']
    assert v['feel_6h'].startswith('우리 가게 좋음 1, 아쉬움 1(좋은 감정 2위/2곳, 1위 other-shop 좋음 2') and v['bad_6h'][0].startswith('b-2 찜찜하네'), v
    s1 = a['test_saved']
    assert len(s1['t']) == 4 and len(s1['f']) == 4, s1
    # the same snapshot again adds nothing; entries older than 6 h drop out
    a2 = dict(base, test_vw=s1)
    run(a2, kit)
    assert len(a2['test_saved']['t']) == 4 and len(a2['test_saved']['f']) == 4, a2['test_saved']
    a3 = dict(base, test_vw=s1, test_now=N + 7 * 3600, test_village={'in_town': []})
    y = run(a3, kit)
    assert a3['test_saved']['t'] == {} and a3['test_saved']['f'] == {} and y['village']['needs_1h'] == [] and y['village']['customers_1h'] == 0, (a3['test_saved'], y['village'])
    # an hour later the thoughts still count for 6 h of storage but not for needs_1h
    a4 = dict(base, test_vw=s1, test_now=N + 2 * 3600, test_village={'in_town': []})
    z = run(a4, kit)
    assert len(a4['test_saved']['t']) == 4 and z['village']['needs_1h'] == [] and z['village']['feel_6h'].startswith('우리 가게 좋음 1, 아쉬움 1'), z['village']
    # the village cannot be read: the rest of the brief still comes back
    w = run(dict(base, test_village='down'), kit)
    assert 'error' in w['village'] and w['balance'] == 2352802 and len(w['stock']) == 3, w
    # 60 SKUs stay well under the 6,000-character observation limit
    big = dict(INV, units=[unit(i, 'G%07d' % i, '아주 긴 이름의 식품 상품 이름 %d번' % i) for i in range(60)])
    b = run(dict(base, test_inv=big), kit)
    assert len(json.dumps(b, ensure_ascii=False)) < 5000, len(json.dumps(b, ensure_ascii=False))
