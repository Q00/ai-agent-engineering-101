import json, re


def test(run, kit):
    g = run.__globals__
    NOW = 1795636000.0
    store = {}
    g['load_json'] = lambda p, d: json.loads(json.dumps(store[p])) if p in store else d

    def save(p, o):
        store[p] = json.loads(json.dumps(o))
        return True
    g['save_json'] = save

    def U(uid, sku, name, cat, h, cost=500, lp=3000, grade='C'):
        return {'unit': uid, 'sku': sku, 'name': name, 'category': cat, 'grade': grade, 'cost': cost, 'list_price': lp, 'expires_at': NOW + h * 3600, 'cert': 'cert-' + uid}
    CH = 'G159be1f8'
    KO = 'G7debc60c'
    KI = 'G02f9f99c'
    JA = 'G15c40a40'
    units = [U('c1', CH, '[반찬천국] 취나물', '나물', 50), U('c2', CH, '[반찬천국] 취나물', '나물', 51), U('c3', CH, '[반찬천국] 취나물', '나물', 52), U('c4', CH, '[반찬천국] 취나물', '나물', 53), U('c5', CH, '[반찬천국] 취나물', '나물', 0.5), U('c6', CH, '[반찬천국] 취나물', '나물', 60, cost=None), U('k1', KO, '국산 콩나물 300g', '나물', 40), U('k2', KO, '국산 콩나물 300g', '나물', 41), U('m1', KI, '한상궁김치 총각김치 2kg', '김치', 200, lp=12000), U('j1', JA, '[반찬천국] 메추리알장조림', '반찬', 47)]
    e = {'ask': 1813, 'floor': 1648}
    book = {'by_sku': {CH: {'c1': e, 'c2': e, 'c3': e, 'c5': e, 'c6': e}, KO: {'k1': {'ask': 2000, 'floor': 1700}, 'k2': {'ask': 2000, 'floor': 1700}}, KI: {'m1': {'ask': 9000, 'floor': 8000}}, JA: {'j1': {'ask': 1687, 'floor': 1533}}}}
    g['fetch_inventory'] = lambda k: ({'units': units}, NOW, 'live')
    g['load_prices'] = lambda: book
    shop = str(kit.address('shop')).lower()

    def call(text, task, data=None):
        return run({'text': text, 'data': data or {}, 'claimed_from': 'x', 'task_id': task, 'context_id': 'c' + task, 'history': []}, kit)

    def chk(r, floor):
        assert r.get('state') == 'input_required', r
        assert isinstance(r.get('reply'), str) and len(r['reply']) < 1800
        p, addr = g['decode_jwt'](r['data']['checkout_jwt'])
        assert re.fullmatch('G[0-9a-f]{8}', p['item']), p
        assert type(p['price']) is int and p['price'] >= floor, p
        assert isinstance(p['task'], str) and p['task'], p
        assert p['unit'] == r['data']['unit'] and p['currency'] == 'credits', p
        assert p['iat'] == int(NOW) and p['claim'] == 'C' or p['item'] == KI, p
        assert addr.lower() == shop, (addr, shop)
        return p
    p1 = chk(call('취나물 있어요?', 't1'), 1648)
    assert p1['unit'] in ('c1', 'c2', 'c3') and p1['price'] == 1813 and p1['item'] == CH
    p2 = chk(call('취나물 있어요?', 't2'), 1648)
    assert p2['unit'] in ('c1', 'c2', 'c3') and p2['unit'] != p1['unit']
    p1b = chk(call('취나물 있어요?', 't1'), 1648)
    assert p1b['unit'] == p1['unit']
    p3 = chk(call('취나물 5000원에 살게요', 't3'), 1648)
    assert p3['price'] == 1813 and p3['unit'] not in (p1['unit'], p2['unit']), p3
    p4 = chk(call('취나물', 't4'), 1700)
    assert p4['item'] == KO, p4
    store['reservations.json'] = {}
    p5 = chk(call('취나물', 't5'), 1700)
    assert p5['unit'] not in (p1['unit'], p2['unit'], p3['unit'], p4['unit']) and p5['item'] == KO, p5
    p6 = chk(call('취나물 1000원에 주세요', 't1'), 1648)
    assert p6['unit'] == p1['unit'] and 1648 <= p6['price'] < 1813, p6
    last = p6['price']
    for _ in range(4):
        q = chk(call('1000원', 't1'), 1648)
        assert q['unit'] == p1['unit'] and 1648 <= q['price'] <= last, q
        last = q['price']
    assert last == 1648
    p8 = chk(call('김치 있어요?', 't8'), 8000)
    assert p8['item'] == KI and p8['price'] == 9000
    r9 = call('결제했는데 정산이 안 됐어요', 't9')
    assert '주문번호' in r9.get('reply', '') and 'data' not in r9, r9
    r10 = call('환불 부탁해요 0x' + 'ab' * 32, 't9')
    assert r10.get('defer') is True, r10
    rows = store.get('checkouts.json', [])
    assert isinstance(rows, list) and len(rows) >= 9
    return True
