import base64, copy, json

RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
M64 = (1 << 64) - 1


def rol(v, n):
    return ((v << n) | (v >> (64 - n))) & M64 if n else v


def kf(A):
    for rc in RC:
        C = [A[x] ^ A[x + 5] ^ A[x + 10] ^ A[x + 15] ^ A[x + 20] for x in range(5)]
        D = [C[(x - 1) % 5] ^ rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [A[i] ^ D[i % 5] for i in range(25)]
        B = [0] * 25
        for x in range(5):
            for y in range(5):
                B[y + 5 * ((2 * x + 3 * y) % 5)] = rol(A[x + 5 * y], ROT[x][y])
        A = [B[i] ^ ((~B[(i % 5 + 1) % 5 + 5 * (i // 5)]) & B[(i % 5 + 2) % 5 + 5 * (i // 5)]) for i in range(25)]
        A[0] ^= rc
    return A


def keccak(data):
    m = bytearray(data)
    m.append(1)
    while len(m) % 136:
        m.append(0)
    m[-1] |= 0x80
    A = [0] * 25
    for off in range(0, len(m), 136):
        for i in range(17):
            A[i] ^= int.from_bytes(m[off + 8 * i:off + 8 * i + 8], 'little')
        A = kf(A)
    return b''.join(A[i].to_bytes(8, 'little') for i in range(4))


P = 2 ** 256 - 2 ** 32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def padd(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    if a == b:
        l = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else:
        l = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (l * l - a[0] - b[0]) % P
    return (x, (l * (a[0] - x) - a[1]) % P)


def pmul(k, pt):
    r = None
    while k:
        if k & 1:
            r = padd(r, pt)
        pt = padd(pt, pt)
        k >>= 1
    return r


def recover(h, sig):
    r = int.from_bytes(sig[:32], 'big')
    s = int.from_bytes(sig[32:64], 'big')
    v = sig[64]
    if v >= 27:
        v -= 27
    y = pow((r ** 3 + 7) % P, (P + 1) // 4, P)
    if y % 2 != v % 2:
        y = P - y
    e = int.from_bytes(h, 'big')
    ri = pow(r, -1, N)
    Q = padd(pmul(s * ri % N, (r, y)), pmul((-e * ri) % N, G))
    return '0x' + keccak(Q[0].to_bytes(32, 'big') + Q[1].to_bytes(32, 'big'))[-20:].hex()


def b64u(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def legacy(run, kit, store):
    assert keccak(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    g = run.__globals__
    NOW = 1795650000.0

    def U(uid, sku, name, grade, hours, cat='채소'):
        return {'unit': uid, 'sku': sku, 'name': name, 'category': cat, 'grade': grade, 'list_price': 4900, 'expires_at': NOW + hours * 3600, 'cert': {'grade': grade, 'unit': uid}}

    INV = [U('u-c1', 'Gchwi', '국산 취나물 300g', 'B', 20), U('u-c2', 'Gchwi', '국산 취나물 300g', 'B', 30), U('u-c3', 'Gchwi', '국산 취나물 300g', 'C', 10),
           U('u-short', 'Gchwi', '국산 취나물 300g', 'A', 4), U('u-old', 'Gchwi', '국산 취나물 300g', 'A', 0.5), U('u-ng', 'Gchwi', '국산 취나물 300g', None, 40),
           U('u-k1', 'G7debc60c', '꼬불이 콩나물 1kg', 'C', 8), U('u-s1', 'G5a170ced', '숙주나물 콩나물 사촌', 'C', 9),
           U('u-km', 'Ga6acb15a', '전라도 김치', 'C', 30, '반찬'), U('u-ck', 'Gchong', '총각김치 1kg', 'B', 60, '반찬'),
           U('u-m1', 'Gmyul', '멸치볶음 200g', 'B', 30, '반찬'), U('u-m2', 'Gmyul', '멸치볶음 200g', 'B', 30, '반찬')]
    PR = {'by_sku': {'Gchwi': {'ask': 2370, 'floor': 2000}, 'G7debc60c': {'ask': 2800, 'floor': 2400}, 'G5a170ced': {'ask': 1500}, 'Gchong': {'ask': 6000}, 'Gmyul': {'ask': 3000}}}
    fill_floor(PR)
    g['read_json'] = lambda n, d: copy.deepcopy(store.get(n, d))
    g['write_json'] = lambda n, o: store.__setitem__(n, copy.deepcopy(o)) or True
    g['market_now'] = lambda kit: NOW
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV)
    g['sold_units'] = lambda kit: set()
    g['load_catalog'] = lambda kit: {}
    g['listed_shop_url'] = lambda kit: 'https://listed.example'
    g['load_prices'] = lambda: copy.deepcopy(PR)
    cv = g['counter_value']
    assert cv('1kg 500g') is None and cv('취나물 300g') is None
    assert cv('2500에 돼요?') == 2500 and cv('2만원') == 20000

    def call(text, ctx, cust='x'):
        return run({'text': text, 'data': None, 'claimed_from': cust, 'task_id': ctx, 'context_id': ctx, 'history': []}, kit)

    def co(r):
        return ((r.get('data') or {}).get('checkout')) if isinstance(r, dict) else None

    # (c) greetings and filler: menu, no phantom item, no checkout
    for i, t in enumerate(['안녕하세요', '안녕하세요 오늘 저녁 좀 지금 네']):
        r = call(t, 'g%d' % i, 'greet')
        assert r.get('state') == 'input_required' and not (r.get('data') or {}).get('checkout_jwt'), r
        assert '안녕하세' not in r['reply'] and '없습니다' not in r['reply'] and '크레딧' in r['reply'], r
    # (b) named item: one offer, completed, checkout signed by the shop wallet
    r = call('콩나물 있어요?', 'k1', 'h')
    p = co(r)
    assert p['item'] == 'G7debc60c' and p['unit'] == 'u-k1' and p['price'] == 2800, r
    assert r['state'] == 'completed' and '정가' in r['reply']
    assert isinstance(p['task'], str) and type(p['price']) is int and p['currency'] == 'credits'
    h, pl, sg = r['data']['checkout_jwt'].split('.')
    assert json.loads(b64u(h))['alg'] == 'EIP191'
    assert json.loads(b64u(pl).decode('utf-8'))['unit'] == 'u-k1'
    msg = (h + '.' + pl).encode()
    digest = keccak(b'\x19Ethereum Signed Message:\n' + str(len(msg)).encode() + msg)
    assert recover(digest, b64u(sg)).lower() == str(kit.address('shop')).lower()
    # (f) haggle on a WEAK unit (grade C): 95%, 90%, then 85% of the ask, same unit
    r2 = call('깎아주세요', 'k2', 'h')
    p2 = co(r2)
    assert p2['unit'] == 'u-k1' and p2['price'] == 2660 and p2['id'] != p['id'] and r2['state'] == 'completed', r2
    r3 = call('500', 'k3', 'h')
    assert co(r3)['price'] == 2520, r3
    r4 = call('더 싸게 안 돼요?', 'k4', 'h')
    p4 = co(r4)
    assert p4['price'] == 2400 and '마지막' in r4['reply'], r4
    r5 = call('300', 'k5', 'h')
    p5 = co(r5)
    assert p5['price'] == p4['price'] and p5['unit'] == 'u-k1', r5
    res = store['reservations.json']
    assert res['u-k1']['checkout'] == p5['id'] and res['u-k1']['claimed_from'] == 'h'
    # three customers get three different units; never under 6 h
    seen = []
    for i, t in enumerate(['취나물 300g 있어요?', '취나물 있어요?', '취나물 주세요']):
        q = call(t, 'c%d' % i, 'cc%d' % i)
        pq = co(q)
        assert q['state'] == 'completed' and pq['item'] == 'Gchwi' and pq['price'] == 2370, q
        assert pq['shop_url'] == 'https://listed.example' and isinstance(pq['task'], str)
        assert pq['claim'] == next(u['grade'] for u in INV if u['unit'] == pq['unit'])
        seen.append(pq['unit'])
    assert len(set(seen)) == 3 and not set(seen) & {'u-old', 'u-ng', 'u-short'}, seen
    q = call('취나물 있어요?', 'c9', 'cc9')
    if co(q):
        assert co(q)['unit'] not in ('u-ng',) + tuple(seen)
        assert '남은 유통기한' in q['reply'], q
    # (a) race: one 총각김치 unit, two customers
    a = call('총각김치 주세요', 't1', 'A')
    pa = co(a)
    assert pa['unit'] == 'u-ck' and pa['item'] == 'Gchong' and a['state'] == 'completed', a
    b = call('총각김치 주세요', 't2', 'B')
    assert (co(b) or {}).get('unit') != 'u-ck', b
    if co(b):
        assert co(b)['item'] == 'Gmyul' and '지금 없습니다' in b['reply'], b
    a2 = call('총각김치 있어요?', 't3', 'A')
    assert co(a2)['id'] == pa['id'], a2
    # (e) acceptance returns the same checkout
    a3 = call('살게요', 't4', 'A')
    assert a3['state'] == 'completed' and co(a3)['id'] == pa['id'] and a3['data']['checkout_jwt'] == a['data']['checkout_jwt'], a3
    # (g) unstocked item: said out, same kind only
    k = call('김치 있어요?', 'z1', 'C')
    assert '없습니다' in k.get('reply', ''), k
    if co(k):
        assert co(k)['item'] == 'Gmyul' and co(k)['unit'] not in ('u-ck',), k
    d0 = call('깍두기 있어요?', 'z2', 'D')
    assert '지금 없습니다' in d0['reply'] and not co(d0), d0
    # refund path
    d = call('결제했는데 정산이 안 됐어요. 주문 co-abc12345 tx 0x' + 'ab' * 32, 'r1')
    assert d == {'defer': True}, d
    d2 = call('돈 보냈는데 환불해 주세요', 'r2')
    assert '주문번호' in d2['reply'] and 'data' not in d2


PATCHED = ['read_json', 'write_json', 'market_now', 'load_inventory', 'sold_units', 'load_catalog', 'listed_shop_url', 'load_prices']
NOW2 = 1795650000.0


def mk(uid, sku, name, grade, hours, cat='식품'):
    return {'unit': uid, 'sku': sku, 'name': name, 'category': cat, 'grade': grade, 'list_price': 6000,
            'expires_at': (NOW2 + hours * 3600) if hours is not None else None, 'cert': {'grade': grade, 'unit': uid}}


def setup(run, store, inv, pr):
    g = run.__globals__
    pr = fill_floor(copy.deepcopy(pr))
    store.clear()
    store.update({'prices.json': copy.deepcopy(pr), 'reservations.json': {}, 'checkouts.json': [], 'customers.json': {}, 'offers_log.json': [], 'unmet.json': {}})
    g['read_json'] = lambda n, d: copy.deepcopy(store[n]) if n in store else copy.deepcopy(d)
    g['write_json'] = lambda n, o: store.__setitem__(n, copy.deepcopy(o)) or True
    g['market_now'] = lambda kit: NOW2
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(inv)
    g['sold_units'] = lambda kit: set()
    g['load_catalog'] = lambda kit: {}
    g['listed_shop_url'] = lambda kit: 'https://listed.example'
    g['load_prices'] = lambda: copy.deepcopy(store.get('prices.json', pr))


def say(run, kit, text, cust, n):
    r = run({'text': text, 'data': None, 'claimed_from': cust, 'task_id': 'n%d' % n, 'context_id': 'n%d' % n, 'history': []}, kit)
    return r, ((r.get('data') or {}).get('checkout') if isinstance(r, dict) else None)


def case_good(run, kit, store):
    setup(run, store, [mk('u-ap', 'Gapple', '국산 사과 1봉', 'A', 480)], {'by_sku': {'Gapple': {'ask': 3418}}})
    r, p = say(run, kit, '사과 있어요?', 'g1', 1)
    assert p['price'] == 3418 and p['item'] == 'Gapple' and p['unit'] == 'u-ap', r
    r1, p1 = say(run, kit, '1000원에 주세요', 'g1', 2)
    assert p1['price'] == 3418 and r1['state'] == 'completed' and '더는 어렵습니다' in r1['reply'], r1
    r2, p2 = say(run, kit, '좀 깎아주세요', 'g1', 3)
    assert p2['price'] == 3418 and p2['id'] == p['id'] and type(p2['price']) is int, r2


def case_weak(run, kit, store):
    setup(run, store, [mk('u-tw', 'Gtowel', '고급 수건 세트', 'C', None)], {'by_sku': {'Gtowel': {'ask': 5000}}})
    r, p = say(run, kit, '수건 있어요?', 'w1', 1)
    assert p['price'] == 5000, r
    ids = {p['id']}
    for i, want in enumerate([4750, 4500, 4250, 4250]):
        rr, pp = say(run, kit, '1000원에 주세요', 'w1', 10 + i)
        assert pp['price'] == want and pp['unit'] == 'u-tw' and pp['item'] == 'Gtowel' and rr['state'] == 'completed', (want, rr)
        assert isinstance(pp['task'], str) and type(pp['price']) is int and pp['id'] not in ids
        ids.add(pp['id'])
        if want == 4250:
            assert '마지막' in rr['reply'], rr


def case_food(run, kit, store):
    setup(run, store, [mk('u-tf', 'Gtofu', '국산 두부 1모', 'A', 30)], {'by_sku': {'Gtofu': {'ask': 4000}}})
    r, p = say(run, kit, '두부 있어요?', 'f1', 1)
    assert p['price'] == 4000, r
    assert '약 30시간' in r['reply'], r
    r1, p1 = say(run, kit, '비싸요', 'f1', 2)
    assert p1['price'] == 3800 and p1['id'] != p['id'], r1


def case_accept(run, kit, store):
    setup(run, store, [mk('u-tf', 'Gtofu', '국산 두부 1모', 'A', 30)], {'by_sku': {'Gtofu': {'ask': 4000}}})
    say(run, kit, '두부 있어요?', 'a1', 1)
    r1, p1 = say(run, kit, '비싸요', 'a1', 2)
    r2, p2 = say(run, kit, '살게요', 'a1', 3)
    assert r2['state'] == 'completed' and p2['price'] == 3800 and p2['id'] == p1['id'], r2
    assert r2['data']['checkout_jwt'] == r1['data']['checkout_jwt']


def _old_case_match(run, kit, store):
    inv = [mk('u-rice', 'Grice', '더알찬곡물 국산 현미 2kg', 'A', None, '쌀/잡곡'),
           mk('u-pop1', 'Gpop', '[오가닉스토리] 고소한 현미뻥튀기', 'A', None, '과자'),
           mk('u-pop2', 'Gpop', '[오가닉스토리] 고소한 현미뻥튀기', 'A', None, '과자'),
           mk('u-cof', 'Gcof', 'UCC 하와이 코나 커피 337ml 12개입', 'A', None, '음료>커피'),
           mk('u-tea', 'Gtea', '유기농 허브차 삼각티백 모음', 'A', None, '음료>전통차'),
           mk('u-nd', 'Gnd', '삶지 않고 바로 먹는 저칼로리 간편 곤약 순두부면', 'A', 100, '면')]
    pr = {'by_sku': {'Grice': {'ask': 9000}, 'Gpop': {'ask': 3000}, 'Gcof': {'ask': 20000}, 'Gtea': {'ask': 5000}, 'Gnd': {'ask': 2500}}}
    setup(run, store, inv, pr)
    r, p = say(run, kit, '현미 있어요?', 'm1', 1)
    assert p and p['item'] == 'Grice' and p['unit'] == 'u-rice' and type(p['price']) is int and r['state'] == 'completed', r
    r, p = say(run, kit, '커피 얼마예요?', 'm2', 2)
    assert p and p['item'] == 'Gcof' and p['unit'] == 'u-cof' and isinstance(p['task'], str), r
    r, p = say(run, kit, '냉장 두부 한 모 있어요?', 'm3', 3)
    assert not p and r['reply'].startswith('두부') and '지금 없습니다' in r['reply'] and r['state'] == 'input_required', r
    r, p = say(run, kit, '삼겹살 있나요?', 'm4', 4)
    assert not p and r['reply'].startswith('삼겹살') and r['state'] == 'input_required', r
    r, p = say(run, kit, '전통차 있어요?', 'm5', 5)
    assert not p and r['reply'].startswith('전통차') and '비슷한 것으로' in r['reply'] and r['state'] == 'input_required', r
    r, p = say(run, kit, '네 그걸로 주세요', 'm5', 6)
    assert p and p['item'] == 'Gtea' and p['unit'] == 'u-tea' and p['price'] == 5000 and r['state'] == 'completed', r
    un = store.get('unmet.json') or {}
    assert '두부' in un and '삼겹살' in un and '전통차' in un, un


def test(run, kit):
    g = run.__globals__
    saved = {k: g[k] for k in PATCHED}
    mem = {}
    g['read_json'] = lambda n, d: copy.deepcopy(mem[n]) if n in mem else copy.deepcopy(d)
    g['write_json'] = lambda n, o: mem.__setitem__(n, copy.deepcopy(o)) or True
    try:
        for fn in (case_unmet, case_no_waitlist, legacy, case_good, case_weak, case_food, case_accept, case_match, case_menu, case_spec, case_nofixed, case_push_good, case_push_weak, case_nocat, case_menu_best, case_menu_life, case_seven, case_vague, case_named_one, case_accept_same, case_superseded, case_v18, case_accept_fix, case_owner3, case_offer_clamp, case_fresh, case_fresh2, case_longmsg, case_tissue, case_nouns, case_offer_mode, case_hand_over, case_hm_one, case_defer_rules, case_now_none, case_lock_recheck, case_claim, case_grade_words, case_grade_words2, case_v27_oos, case_v27_live, case_v28_res, case_v28_more, case_v29, case_v30, case_v30_held, case_v31, case_v32, case_v33, case_v34, case_v35, case_v36, case_v37, case_v38, case_v39, case_v40, case_v41, case_v42, case_v43, case_v44, case_v45, case_v46):
            store = {}
            setup(run, store, [], {})
            fn(run, kit, store)
    finally:
        for k, v in saved.items():
            g[k] = v


def case_menu(run, kit, store):
    inv = [mk('u-km', 'Gkim', '[오가닉스토리] 국산 김치 1kg', 'A', 436, '반찬'),
           mk('u-rc', 'Grc', '햅쌀 10kg', 'A', None, '쌀'),
           mk('u-chip', 'Gchip', '알새우칩 대용량 오리지널', 'A', None, '과자')]
    setup(run, store, inv, {'by_sku': {'Gkim': {'ask': 8000}, 'Grc': {'ask': 30000}, 'Gchip': {'ask': 2500}}})
    r, p = say(run, kit, '안녕하세요, 오늘 저녁 반찬거리 좀 사려는데 뭐 있어요?', 'v1', 1)
    rep = r['reply']
    assert not p and r['state'] == 'input_required' and '없습니다' not in rep, r
    assert '김치' in rep and ('알새우칩' not in rep or rep.index('김치') < rep.index('알새우칩')), r
    assert '[오가닉' not in rep and rep.startswith('지금 이런 것들이 있습니다: ') and '어떤 걸로 드릴까요?' in rep, r
    r, p = say(run, kit, '김치 있어요?', 'v2', 2)
    assert p and p['item'] == 'Gkim' and p['unit'] == 'u-km' and type(p['price']) is int and r['state'] == 'completed', r
    assert '약 18일' in r['reply'] and '[오가닉' not in r['reply'], r


def case_match(run, kit, store):
    inv = [mk('u-milk', 'Gmilk', '소화가잘되는우유 오리지널 190ML 24팩', 'A', 200, '식품>계란/유제품>우유/두유'),
           mk('u-ssal', 'Gssal', '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급', 'A', None, '식품>시리얼/곡물/콩류>곡물'),
           mk('u-ck', 'Gchong', '한상궁김치 총각김치 2kg/단단한 알타리 무김치', 'A', 400, '식품>김치/반찬/즉석요리>김치'),
           mk('u-pg', 'Gpogi', '[호랑이김치] 국산100% 전라도 포기김치 김장 배추김치 2kg', 'A', 400, '식품>김치/반찬/즉석요리>김치'),
           mk('u-tofu', 'Gtofu', '온밀담 두부 어묵바 150g x 5팩', 'A', 100, '식품>기타 가공식품>기타 가공식품'),
           mk('u-pop', 'Gpop', '[오가닉스토리] 고소한 현미뻥튀기', 'A', None, '식품>기타 가공식품>과자'),
           mk('u-hm', 'Ghyun', '더알찬곡물 국산 현미 2kg 1봉', 'A', None, '식품>시리얼/곡물/콩류>곡물'),
           mk('u-cof', 'Gcof', 'UCC 하와이 코나 커피 337ml 12개입', 'B', None, '식품>음료>커피/차'),
           mk('u-tea', 'Gtea', '유기농 허브차 삼각티백 모음', 'A', None, '식품>음료>커피/차')]
    pr = {'by_sku': {'Gmilk': {'ask': 15000}, 'Gssal': {'ask': 9000}, 'Gchong': {'ask': 12000}, 'Gpogi': {'ask': 13000}, 'Gtofu': {'ask': 4000}, 'Gpop': {'ask': 3000}, 'Ghyun': {'ask': 9500}, 'Gcof': {'ask': 20000}, 'Gtea': {'ask': 5000}}}
    setup(run, store, inv, pr)
    replies = []
    for i, (t, want) in enumerate([('우유 주세요', ('Gmilk',)), ('쌀 있나요?', ('Gssal',)), ('김치로 주세요', ('Gchong', 'Gpogi')),
                                    ('현미 있어요?', ('Ghyun',)), ('커피 얼마예요?', ('Gcof',)), ('차 있어요?', ('Gtea',))]):
        r, p = say(run, kit, t, 'mm%d' % i, 100 + i)
        replies.append(r.get('reply', ''))
        assert p and p['item'] in want and r['state'] == 'completed', (t, r)
        assert isinstance(p['task'], str) and type(p['price']) is int and p['currency'] == 'credits', r
    r, p = say(run, kit, '냉장 두부 한 모 있어요?', 'tf', 200)
    replies.append(r['reply'])
    assert not p and r['state'] == 'input_required', r
    assert r['reply'].startswith('두부') and '지금 없습니다' in r['reply'] and '비슷한' not in r['reply'], r
    assert r['reply'].count('크레딧') <= 5, r
    r, p = say(run, kit, '삼겹살 있나요?', 'sg', 202)
    replies.append(r['reply'])
    assert not p and '삼겹살은 지금 없습니다' in r['reply'] and '지금 이런 것들이 있습니다: ' in r['reply'] and r['state'] == 'input_required', r
    for x in replies:
        assert '어서 오세요! 지금 드릴 수 있는 것' not in x, x
    un = store.get('unmet.json') or []
    ws = [w for e in un for w in e.get('words', [])]
    assert isinstance(un, list) and '두부' in ws and '삼겹살' in ws, un


def case_nofixed(run, kit, store):
    g = run.__globals__
    assert 'OVERRIDE' not in g and 'BLOCK' not in g
    inv = [mk('u-w1', 'Gwater', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수'),
           mk('u-ch', 'Gchip', '알새우칩 대용량 오리지널', 'A', None, '식품>과자')]
    setup(run, store, inv, {'by_sku': {'Gwater': {'ask': 4000}, 'Gchip': {'ask': 9000}}})
    r, p = say(run, kit, '생수 있어요?', 'nf1', 1)
    assert p and p['item'] == 'Gwater' and p['unit'] == 'u-w1' and type(p['price']) is int and isinstance(p['task'], str), r
    r, p = say(run, kit, '삼겹살 있나요?', 'nf2', 2)
    assert not p and '알새우칩' not in r['reply'] and r['state'] == 'input_required', r


def case_spec(run, kit, store):
    inv = [mk('u-c1', 'Gchwi', '국산 취나물 300g', 'C', 40, '식품>나물'),
           mk('u-c2', 'Gchwi', '국산 취나물 300g', 'C', 40, '식품>나물'),
           mk('u-cof', 'Gcof', 'UCC 하와이 코나 커피 337ml 12개입', 'B', None, '식품>음료>커피/차'),
           mk('u-tea', 'Gtea', '유기농 허브차 삼각티백 모음', 'A', None, '식품>음료>커피/차'),
           mk('u-nd', 'Gnd', '삶지 않고 바로 먹는 저칼로리 간편 곤약 순두부면', 'A', 100, '식품>면')]
    pr = {'by_sku': {'Gchwi': {'ask': 3000, 'floor': 2700}, 'Gcof': {'ask': 20000}, 'Gtea': {'ask': 5000}, 'Gnd': {'ask': 1500}}}
    setup(run, store, inv, pr)
    r, p = say(run, kit, '안녕하세요', 's1', 1)
    assert not p and r['state'] == 'input_required', r
    r, p = say(run, kit, '취나물 주세요', 's1', 2)
    assert p['item'] == 'Gchwi' and p['price'] == 3000 and r['state'] == 'completed' and type(p['price']) is int and isinstance(p['task'], str), r
    r1, p1 = say(run, kit, '살게요', 's1', 3)
    assert p1['id'] == p['id'] and r1['state'] == 'completed', r1
    r2, p2 = say(run, kit, '비싸요', 's1', 4)
    assert p2['price'] == 2850 and p2['id'] != p['id'] and p2['unit'] == p['unit'], r2
    r3, p3 = say(run, kit, '비싸요', 's1', 5)
    assert p3['price'] == 2700 and '마지막' in r3['reply'], r3
    r4, p4 = say(run, kit, '100원에 주세요', 's1', 6)
    assert p4['price'] == 2700 and p4['price'] > int(3000 * 0.85), r4
    r, p = say(run, kit, '두부 있어요?', 's2', 7)
    rep = r['reply']
    assert not p and '없습니다' in rep and '비슷한' not in rep and '저칼로리' not in rep and '현미뻥튀기' not in rep, r
    assert rep.count('크레딧') <= 5 and r['state'] == 'input_required', r
    r, p = say(run, kit, '코나 커피 있어요?', 's3', 8)
    assert p['item'] == 'Gcof' and p['unit'] == 'u-cof' and '허브차' not in r['reply'] and r['state'] == 'completed', r
    r1, p1 = say(run, kit, '깎아주세요', 's3', 9)
    assert p1['id'] == p['id'] and p1['price'] == 20000 and '정가에서 이미 내린 가격이라 더는 어렵습니다' in r1['reply'], r1
    r, p = say(run, kit, '취나물 있어요?', 's4', 10)
    assert p and p['unit'] == 'u-c2', r
    r1, p1 = say(run, kit, '그네 어디네요', 's4', 11)
    assert not p1, r1
    r2, p2 = say(run, kit, '네', 's4', 12)
    assert p2 and p2['id'] == p['id'] and r2['state'] == 'completed', r2


def case_push_good(run, kit, store):
    setup(run, store, [mk('u-g', 'Gkim2', '총각김치 2kg', 'A', None, '식품>김치')], {'by_sku': {'Gkim2': {'ask': 7500}}})
    r, p = say(run, kit, '총각김치 있어요?', 'pg', 1)
    assert p and p['price'] == 7500, r
    for i, t in enumerate(['더요', '조금만 더', '에이 더 안 돼요?']):
        rr, pp = say(run, kit, t, 'pg', 2 + i)
        assert pp and pp['price'] == 7500 and pp['id'] == p['id'] and '더는 어렵습니다' in rr['reply'] and '없습니다' not in rr['reply'], (t, rr)


def case_push_weak(run, kit, store):
    setup(run, store, [mk('u-cf', 'G_coffee', 'UCC 하와이 코나 커피 337ml 12개입', 'C', None, '식품>음료>커피/차')], {'by_sku': {'G_coffee': {'ask': 4900}}})
    r, p = say(run, kit, '커피 있어요?', 'pw', 1)
    assert p and p['price'] == 4900, r
    for i, (t, want) in enumerate([('비싸요', 4655), ('더요', 4410), ('조금만 더', 4165), ('에이 더 안 돼요?', 4165), ('100원', 4165)]):
        rr, pp = say(run, kit, t, 'pw', 2 + i)
        assert pp and pp['price'] == want and pp['item'] == 'G_coffee' and pp['unit'] == 'u-cf' and type(pp['price']) is int and isinstance(pp['task'], str) and rr['state'] == 'completed', (t, rr)
        last = pp
    ra, pa = say(run, kit, '그럼 살게요', 'pw', 9)
    assert pa and pa['price'] == 4165 and pa['id'] == last['id'] and ra['state'] == 'completed', ra


def case_nocat(run, kit, store):
    inv = [mk('u-mq', 'Gmq', '메추리알장조림 300g', 'A', 100, '식품>반찬')]
    setup(run, store, inv, {'by_sku': {'Gmq': {'ask': 4000}}})
    run.__globals__['load_catalog'] = lambda kit: {'Gtofu': {'name': '국산 두부 1모', 'category': '식품>반찬'}}
    r, p = say(run, kit, '두부 있어요?', 'nc', 1)
    assert not p and '지금 없습니다' in r['reply'] and '같은 종류로는 메추리알' not in r['reply'] and r['state'] == 'input_required', r


def case_menu_best(run, kit, store):
    inv = [mk('u-k1', 'Gk1', '국산 김치 1kg', 'C', 100, '식품>김치'),
           mk('u-k2', 'Gk2', '포기김치 2kg', 'A', 300, '식품>김치'),
           mk('u-k3', 'Gk2', '포기김치 2kg', 'B', 50, '식품>김치')]
    setup(run, store, inv, {'by_sku': {'Gk1': {'ask': 5000}, 'Gk2': {'ask': 9000}}})
    r, p = say(run, kit, '뭐 있어요?', 'mb', 1)
    assert not p and '포기김치' in r['reply'] and 'A등급' in r['reply'] and 'C등급' not in r['reply'], r


def case_menu_life(run, kit, store):
    inv = [mk('u-r', 'Grc', '햅쌀 10kg', 'A', 2, '식품>쌀'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'Grc': {'ask': 30000}, 'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '뭐 있어요?', 'ml', 1)
    rep = r['reply']
    assert not p and r['state'] == 'input_required', r
    assert '생수' in rep and '4,000 크레딧' in rep and '햅쌀' not in rep, r


def case_seven(run, kit, store):
    inv = [mk('u-c1', 'Gchwi', '국산 취나물 300g', 'C', 40, '식품>나물'),
           mk('u-hm', 'Ghyun', '더알찬곡물 국산 현미 2kg 1봉', 'A', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gchwi': {'ask': 3000}, 'Ghyun': {'ask': 9500}}})
    r, p = say(run, kit, '안녕하세요', 'q', 1)
    assert not p and r['state'] == 'input_required', r
    r, p = say(run, kit, '취나물 주세요', 'q', 2)
    assert p and p['item'] == 'Gchwi' and p['price'] == 3000 and r['state'] == 'completed', r
    assert isinstance(p['task'], str) and type(p['price']) is int and p['unit'] == 'u-c1'
    r1, p1 = say(run, kit, '살게요', 'q', 3)
    assert p1['id'] == p['id'] and r1['state'] == 'completed' and '결제서 드렸습니다' in r1['reply'], r1
    r2, p2 = say(run, kit, '비싸요', 'q', 4)
    assert p2['price'] == 2850 and p2['id'] != p['id'] and r2['state'] == 'completed', r2
    r3, p3 = say(run, kit, '두부 있어요?', 'q', 5)
    assert not p3 and '두부는 지금 없습니다' in r3['reply'] and r3['state'] == 'input_required', r3
    r4, p4 = say(run, kit, '현미 있어요?', 'q', 6)
    assert p4 and p4['item'] == 'Ghyun' and p4['price'] == 9500 and r4['state'] == 'completed', r4
    r5, p5 = say(run, kit, '깎아주세요', 'q', 7)
    assert p5['id'] == p4['id'] and '더는 어렵습니다' in r5['reply'] and r5['state'] == 'completed', r5
    r6, p6 = say(run, kit, '살게요', 'new1', 8)
    assert not p6 and r6['state'] == 'input_required', r6
    r7, p7 = say(run, kit, '비싸요', 'new2', 9)
    assert not p7 and r7['state'] == 'input_required', r7


def case_vague(run, kit, store):
    inv = [mk('u-km', 'Gkim', '국산 김치 1kg', 'A', 300, '식품>김치'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수'),
           mk('u-ch', 'Gchip', '알새우칩 대용량 오리지널', 'A', None, '식품>과자')]
    setup(run, store, inv, {'by_sku': {'Gkim': {'ask': 8000}, 'Gw': {'ask': 4000}, 'Gchip': {'ask': 2500}}})
    for i, t in enumerate(['추천 좀 해주세요', '추천해 주세요']):
        r, p = say(run, kit, t, 'vg%d' % i, 1 + i)
        rep = r.get('reply', '')
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', r
        assert '김치' in rep and '크레딧' in rep and '없습니다' not in rep and '어떤 상품을 말씀하시는지' not in rep, r
    r, p = say(run, kit, '김치 있어요?', 'vgk', 5)
    assert p and p['item'] == 'Gkim' and r['state'] == 'completed', r
    r, p = say(run, kit, '다른 거 추천 좀 해주세요', 'vgk', 6)
    assert not p and r['state'] == 'input_required' and '김치' in r['reply'], r


def case_named_one(run, kit, store):
    setup(run, store, [mk('u-n1', 'Gchwi', '국산 취나물 300g', 'B', 100, '식품>나물'), mk('u-n2', 'Gchwi', '국산 취나물 300g', 'B', 100, '식품>나물')], {'by_sku': {'Gchwi': {'ask': 3100}}})
    r, p = say(run, kit, '취나물 주세요', 'no1', 1)
    assert p and r['state'] == 'completed' and r['data'].get('checkout_jwt'), r
    assert p['item'] == 'Gchwi' and p['unit'] in ('u-n1', 'u-n2') and type(p['price']) is int and p['price'] == 3100, r
    assert isinstance(p['task'], str) and p['currency'] == 'credits' and '정가' in r['reply'], r
    assert len(store['checkouts.json']) == 1 and store['reservations.json'][p['unit']]['checkout'] == p['id'], store


def case_accept_same(run, kit, store):
    setup(run, store, [mk('u-a1', 'Ghyun', '국산 현미 2kg', 'A', None, '식품>곡물')], {'by_sku': {'Ghyun': {'ask': 9500}}})
    r, p = say(run, kit, '현미 있어요?', 'ac1', 1)
    assert p and r['state'] == 'completed', r
    for i, t in enumerate(['살게요', '네', '그걸로 할게요', '결제할게요']):
        ra, pa = say(run, kit, t, 'ac1', 2 + i)
        assert ra['state'] == 'completed' and pa and pa['id'] == p['id'] and pa['price'] == 9500, (t, ra)
        assert ra['data']['checkout_jwt'] == r['data']['checkout_jwt'] and '결제서 드렸습니다' in ra['reply'], (t, ra)
    assert len(store['checkouts.json']) == 1, store['checkouts.json']


def case_superseded(run, kit, store):
    setup(run, store, [mk('u-sp', 'Gsp', '고급 수건 세트', 'C', None, '생활')], {'by_sku': {'Gsp': {'ask': 5000}}})
    r, p = say(run, kit, '수건 있어요?', 'sp1', 1)
    r1, p1 = say(run, kit, '비싸요', 'sp1', 2)
    assert p1['unit'] == p['unit'] and p1['id'] != p['id'] and p1['price'] == 4750, r1
    cos = {c['id']: c for c in store['checkouts.json']}
    assert cos[p['id']].get('superseded') is True and cos[p['id']].get('superseded_by') == p1['id'], cos
    assert not cos[p1['id']].get('superseded'), cos
    r2, p2 = say(run, kit, '비싸요', 'sp1', 3)
    cos = {c['id']: c for c in store['checkouts.json']}
    assert cos[p1['id']].get('superseded_by') == p2['id'] and store['reservations.json']['u-sp']['checkout'] == p2['id'], cos


def fill_floor(pr):
    by = pr.get('by_sku') if isinstance(pr, dict) else None
    for v in (by or {}).values():
        if isinstance(v, dict) and 'floor' not in v and not v.get('nofloor') and isinstance(v.get('ask'), int):
            f = v['ask'] // 100 + 510
            if f < v['ask']:
                v['floor'] = f
    return pr


def check_sig(kit, jwt):
    h, pl, sg = jwt.split('.')
    assert json.loads(b64u(h))['alg'] == 'EIP191'
    msg = (h + '.' + pl).encode()
    digest = keccak(b'\x19Ethereum Signed Message:\n' + str(len(msg)).encode() + msg)
    assert recover(digest, b64u(sg)).lower() == str(kit.address('shop')).lower()


def case_v18(run, kit, store):
    inv = [mk('u-v1', 'Gchwi', '국산 취나물 300g', 'C', 40, '식품>나물'),
           mk('u-v2', 'Gchwi', '국산 취나물 300g', 'A', 3, '식품>나물'),
           mk('u-hm', 'G2b27288a', '더알찬곡물 국산 현미 2kg', 'A', None, '식품>곡물'),
           mk('u-pp', 'Gpop', '고소한 현미뻥튀기', 'A', None, '식품>과자'),
           mk('u-dj', 'G1243f9e5', '저칼로리 간편 곤약면', 'A', 100, '식품>두부'),
           mk('u-kn', 'Gkong', '무농약 콩나물 300g', 'A', 100, '식품>나물'),
           mk('u-km', 'Gkim', '국산 김치 1kg', 'A', 300, '식품>김치')]
    pr = {'by_sku': {'Gchwi': {'ask': 1750, 'floor': 1400, 'haggle_min': 1490}, 'G2b27288a': {'ask': 9500, 'floor': 2000},
                     'Gpop': {'ask': 3000, 'floor': 900}, 'G1243f9e5': {'ask': 2500, 'floor': 800},
                     'Gkong': {'ask': 2000, 'nofloor': True}, 'Gkim': {'ask': 8000, 'floor': 1500}}}
    setup(run, store, inv, pr)
    r, p = say(run, kit, '취나물 주세요', 'c', 1)
    assert p and p['item'] == 'Gchwi' and p['unit'] == 'u-v1' and p['price'] == 1750 and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    check_sig(kit, r['data']['checkout_jwt'])
    assert store['reservations.json']['u-v1']['checkout'] == p['id']
    want = '네, 국산 취나물 300g 1,750 크레딧 결제서 드렸습니다. 이 결제서로 바로 결제(buy)하시면 됩니다.'
    for i, t in enumerate(['살게요', '네']):
        ra, pa = say(run, kit, t, 'c', 2 + i)
        assert ra['state'] == 'completed' and ra['reply'] == want and ra['data']['checkout_jwt'] == r['data']['checkout_jwt'], (t, ra)
    ids = {p['id']}
    rh = None
    for i, (t, wp) in enumerate([('비싸요', 1660), ('깎아주세요', 1575), ('비싸요', 1490)]):
        rh, ph = say(run, kit, t, 'c', 5 + i)
        assert ph and ph['price'] == wp and ph['unit'] == 'u-v1' and ph['item'] == 'Gchwi' and ph['id'] not in ids and rh['state'] == 'completed', (t, rh)
        ids.add(ph['id'])
    assert '마지막 가격입니다' in rh['reply'], rh
    r, p = say(run, kit, '현미 있어요?', 'h', 10)
    assert p and p['item'] == 'G2b27288a' and p['unit'] == 'u-hm' and r['state'] == 'completed', r
    r1, p1 = say(run, kit, '비싸요', 'h', 11)
    assert p1 and p1['id'] == p['id'] and r1['data']['checkout_jwt'] == r['data']['checkout_jwt'] and '정가에서 이미 내린 가격이라 더는 어렵습니다' in r1['reply'] and r1['state'] == 'completed', r1
    r, p = say(run, kit, '두부 있어요?', 'd', 12)
    assert not p and 'G1243f9e5' not in json.dumps(r, ensure_ascii=False) and r['reply'].startswith('두부는 지금 없습니다') and r['state'] == 'input_required' and r['reply'].count('크레딧') <= 5, r
    for i, t in enumerate(['안녕하세요', '확인되는', '확인해주세요', '뭐 있어요?', '추천']):
        r, p = say(run, kit, t, 'm%d' % i, 20 + i)
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required' and '없습니다' not in r['reply'] and '크레딧' in r['reply'], (t, r)
    r, p = say(run, kit, '취나물 있어요?', 'x', 30)
    assert not p or (p['unit'] == 'u-v2' and '약 3시간' in r['reply']), r
    r, p = say(run, kit, '콩나물 있어요?', 'k', 31)
    assert not p, r


def case_accept_fix(run, kit, store):
    inv = [mk('u-cf', 'G_coffee', 'UCC 하와이 코나 커피 337ml 12개입', 'C', 120, '식품>음료>커피/차'),
           mk('u-kc', 'Gkim', '국산100% 전라도 포기김치 김장 배추김치', 'B', 300, '식품>김치'),
           mk('u-ws', 'Gw', '풀무원샘물 무라벨 생수 330mL X 20병', 'B', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'G_coffee': {'ask': 4900}, 'Gkim': {'ask': 8200}, 'Gw': {'ask': 2100}}})
    r, p = say(run, kit, '커피를 찾고 있어요. B등급 이상인 상품만 사겠습니다. 조건에 안 맞으면 사지 않을게요.', 'gc', 1)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'completed', r
    assert '커피' in r['reply'] and '없습니다' in r['reply'], r
    t = '가족 식사용 돼지고기를 찾습니다. 지금 판매 가능한 상품의 정확한 이름·수량·등급·남은 소비기한·가격을 알려 주세요. 안내 조건과 checkout 인증서 등급이 모두 일치하는 가게 지갑 서명 checkout이 있을 때만 구매하겠습니다.'
    r, p = say(run, kit, t, 'pk', 2)
    assert r == {'defer': True}, r
    r, p = say(run, kit, '티슈를 찾습니다. 있으면 알려 주세요.', 'ts', 3)
    assert not p and r['reply'].startswith('티슈는 지금은 없습니다'), r


def case_owner3(run, kit, store):
    inv = [mk('u-kC', 'G_kimC', '국산100% 전라도 포기김치 김장 배추김치', 'C', 300, '식품>김치'),
           mk('u-kB', 'G_kimB', '국산100% 전라도 포기김치 김장 배추김치', 'B', 100, '식품>김치'),
           mk('u-ws', 'Gw', '풀무원샘물 무라벨 생수 330mL X 20병', 'B', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'G_kimC': {'ask': 6000}, 'G_kimB': {'ask': 8200}, 'Gw': {'ask': 2100}}})
    r, p = say(run, kit, '김치 주세요. A등급이나 B등급만요.', 'o1', 1)
    assert p and p['item'] == 'G_kimB' and p['unit'] == 'u-kB' and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    check_sig(kit, r['data']['checkout_jwt'])
    g = run.__globals__['grade_cond']
    assert g('A등급이나 B등급만요') == 'B' and g('C등급 말고요') == 'B' and g('B등급 이상') == 'B'
    t = '티슈와 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.'
    r, p = say(run, kit, t, 'o2', 2)
    assert r == {'defer': True}, r


def case_offer_clamp(run, kit, store):
    g = run.__globals__
    inv = [mk('u-oc', 'Goc', '국산 취나물 300g', 'C', 40, '식품>나물')]
    setup(run, store, inv, {'by_sku': {'Goc': {'ask': 2000, 'floor': 1500, 'haggle_min': 1900}}})
    S = {'kit': kit, 'now': NOW2, 'cust': 'oc', 'ctx': 'oc', 'cos': [], 'custs': {}, 'prev': None, 'sold': set()}
    u = copy.deepcopy(inv[0])
    r = g['offer'](S, u, 1000, 2000, 500, 1, '', (2000, 1500, 1900))
    p = r['data']['checkout']
    assert p['price'] == 1900 and type(p['price']) is int and p['item'] == 'Goc' and p['unit'] == 'u-oc' and isinstance(p['task'], str), r
    check_sig(kit, r['data']['checkout_jwt'])
    # fresh row under 6 h: never signed, even if the cached row looked fine
    stale = [mk('u-oc', 'Goc', '국산 취나물 300g', 'C', 3, '식품>나물')]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(stale if k.get('max_age') == 5 else inv)
    S2 = dict(S, cust='oc2', ctx='oc2', cos=[], custs={})
    store['reservations.json'] = {}
    r2 = g['offer'](S2, copy.deepcopy(inv[0]), 2000, 2000, 1500, 0, '', (2000, 1500, 1900))
    assert not (r2.get('data') or {}).get('checkout_jwt'), r2
    # fresh grade is the claim
    regr = [mk('u-oc', 'Goc', '국산 취나물 300g', 'D', 40, '식품>나물')]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(regr if k.get('max_age') == 5 else inv)
    S3 = dict(S, cust='oc3', ctx='oc3', cos=[], custs={})
    store['reservations.json'] = {}
    r3 = g['offer'](S3, copy.deepcopy(inv[0]), 2000, 2000, 1500, 0, '', (2000, 1500, 1900))
    assert r3.get('defer') is True and not (r3.get('data') or {}).get('checkout_jwt'), r3
    # routing: haggle and acceptance resolve to the last-offered SKU; vague gets a menu
    inv2 = [mk('u-a', 'Gchwi', '국산 취나물 300g', 'C', 40, '식품>나물'), mk('u-k', 'Gkim', '국산 김치 1kg', 'A', 300, '식품>김치')]
    setup(run, store, inv2, {'by_sku': {'Gchwi': {'ask': 2000, 'floor': 1500, 'haggle_min': 1900}, 'Gkim': {'ask': 8000, 'floor': 1500}}})
    r, p = say(run, kit, '취나물 주세요', 'rt', 1)
    assert p['item'] == 'Gchwi', r
    r1, p1 = say(run, kit, '비싸요', 'rt', 2)
    assert p1['item'] == 'Gchwi' and p1['price'] == 1900, r1
    r2, p2 = say(run, kit, '비싸요', 'rt', 3)
    assert p2['item'] == 'Gchwi' and p2['price'] >= 1900, r2
    r3, p3 = say(run, kit, '살게요', 'rt', 4)
    assert p3['id'] == p2['id'] and r3['state'] == 'completed', r3
    r4, p4 = say(run, kit, '확인해주세요', 'rv', 5)
    assert not p4 and r4['state'] == 'input_required' and '없습니다' not in r4['reply'], r4


def case_fresh(run, kit, store):
    pr = {'by_sku': {'Gtofu': {'ask': 4000}}}
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부')], pr)
    r, p = say(run, kit, '두부 있어요?', 'fr1', 1)
    assert p and p['unit'] == 'u-s' and p['item'] == 'Gtofu' and p['price'] == 4000 and type(p['price']) is int and isinstance(p['task'], str), r
    assert r['state'] == 'completed' and '남은 유통기한 약 3시간' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    for i, t in enumerate(['두부 있어요? 하루 이상 남은 걸로요', '두부 주세요. 임박한 건 안 사요', '두부 10시간 이상 남은 거 있어요?', '소비기한이 짧으면 사지 않을게요. 두부 있어요?']):
        setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부')], pr)
        r, p = say(run, kit, t, 'fc%d' % i, 10 + i)
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', (t, r)
        assert '약 3시간' in r['reply'] and '두부' in r['reply'], (t, r)
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-l', 'Gtofu', '국산 두부 1모', 'B', 30, '식품>두부')], pr)
    r, p = say(run, kit, '두부 주세요. 하루 이상 남은 걸로요', 'fl', 20)
    assert p and p['unit'] == 'u-l' and p['price'] == 4000 and r['state'] == 'completed', r
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-m', 'Gtofu', '국산 두부 1모', 'A', 12, '식품>두부')], pr)
    r, p = say(run, kit, '두부 10시간 이상 남은 거 있어요?', 'fn', 21)
    assert p and p['unit'] == 'u-m', r
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수')], {'by_sku': {'Gtofu': {'ask': 4000}, 'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '뭐 있어요?', 'fm', 22)
    assert not p and '생수' in r['reply'] and '두부' not in r['reply'], r


def case_fresh2(run, kit, store):
    pr = {'by_sku': {'Gtofu': {'ask': 4000}}}
    # (a) only unit under 6 h: offered at the ask with hours stated
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 4, '식품>두부')], pr)
    r, p = say(run, kit, '두부 주세요', 'fa', 1)
    assert p and p['unit'] == 'u-s' and p['item'] == 'Gtofu' and p['price'] == 4000 and type(p['price']) is int and isinstance(p['task'], str), r
    assert r['state'] == 'completed' and '남은 유통기한 약 4시간' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    # (b) 6 h+ unit preferred over a short one, even of a worse grade
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-l', 'Gtofu', '국산 두부 1모', 'C', 10, '식품>두부')], pr)
    r, p = say(run, kit, '두부 있어요?', 'fb', 2)
    assert p and p['unit'] == 'u-l', r
    # (c) freshness word with only short units: no checkout, hours stated
    for i, t in enumerate(['신선한 두부 주세요', '두부 하루 이상 남은 걸로요']):
        setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부')], pr)
        r, p = say(run, kit, t, 'fc%d' % i, 3 + i)
        assert not p and r['state'] == 'input_required' and '약 3시간' in r['reply'], (t, r)
    # (d) vague ask leaves short units out
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수')], {'by_sku': {'Gtofu': {'ask': 4000}, 'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '추천 좀 해주세요', 'fd', 5)
    assert not p and '두부' not in r['reply'] and '생수' in r['reply'], r
    # (e) condition honoured on acceptance and haggle: previous short checkout not reused
    for i, t in enumerate(['하루 이상 남은 걸로 살게요', '비싸요, 하루 이상 남은 걸로요']):
        setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부')], pr)
        r0, p0 = say(run, kit, '두부 있어요?', 'fe%d' % i, 10 + i)
        assert p0 and p0['unit'] == 'u-s', r0
        r, p = say(run, kit, t, 'fe%d' % i, 20 + i)
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required' and '약 3시간' in r['reply'], (t, r)
    # (e2) acceptance with condition switches to a unit that meets it
    setup(run, store, [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부')], pr)
    r0, p0 = say(run, kit, '두부 있어요?', 'fe9', 30)
    store['prices.json'] = store['prices.json']
    inv2 = [mk('u-s', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부'), mk('u-l', 'Gtofu', '국산 두부 1모', 'B', 40, '식품>두부')]
    run.__globals__['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(inv2)
    r, p = say(run, kit, '하루 이상 남은 걸로 살게요', 'fe9', 31)
    assert p and p['unit'] == 'u-l' and p['item'] == 'Gtofu' and type(p['price']) is int, r
    # expired or near-expired units never get a checkout
    setup(run, store, [mk('u-old', 'Gtofu', '국산 두부 1모', 'A', 0.4, '식품>두부'), mk('u-exp', 'Gtofu', '국산 두부 1모', 'A', -1, '식품>두부')], pr)
    r, p = say(run, kit, '두부 주세요', 'fx', 40)
    assert not p and not (r.get('data') or {}).get('checkout_jwt'), r


def case_longmsg(run, kit, store):
    inv = [mk('u-ss', 'Gssal', '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급', 'A', None, '식품>곡물>쌀'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gssal': {'ask': 9000}, 'Gw': {'ask': 4000}}})
    cat = {'Gdet': {'name': '정식수입 세탁세제 3L', 'category': '생활>세제'}, 'Gfr': {'name': '소형 냉장고 120L', 'category': '가전>냉장고'},
           'Gssal': {'name': '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급', 'category': '식품>곡물>쌀'}, 'Gw': {'name': '맑은 생수 2L 6병', 'category': '식품>음료>생수'}}
    run.__globals__['load_catalog'] = lambda kit: cat
    r, p = say(run, kit, '찌개용 아니고 가족이 먹을 백미 2kg 소포장 있나요?', 'lm1', 1)
    assert p and p['item'] == 'Gssal' and p['unit'] == 'u-ss' and p['price'] == 9000 and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    check_sig(kit, r['data']['checkout_jwt'])
    r, p = say(run, kit, '정식수입 세탁세제와 섬유유연제 있나요?', 'lm2', 2)
    assert r == {'defer': True}, r
    r, p = say(run, kit, '오늘 냉장고가 고장나서 교체하려고요', 'lm3', 3)
    assert not p and r['reply'].startswith('냉장고는 지금 없습니다'), r
    r, p = say(run, kit, '게임 하면서 마실 거', 'lm4', 4)
    assert not p and r['reply'].startswith('지금 이런 것들이 있습니다') and r['state'] == 'input_required', r


def case_tissue(run, kit, store):
    inv = [mk('u-kc', 'Gkim', '국산100% 전라도 포기김치 김장 배추김치', 'B', 300, '식품>김치'),
           mk('u-ss', 'Gssal', '2026년 햅쌀 국산 백미 쌀 2kg 소포장', 'C', None, '식품>곡물>쌀'),
           mk('u-ws', 'Gw', '풀무원샘물 무라벨 생수 330mL X 20병', 'B', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gkim': {'ask': 8200}, 'Gssal': {'ask': 3800}, 'Gw': {'ask': 2100}}})
    cat = {'Gkim': {'name': '국산100% 전라도 포기김치 김장 배추김치', 'category': '식품>김치'},
           'Gw': {'name': '풀무원샘물 무라벨 생수 330mL X 20병', 'category': '식품>음료>생수'}}
    run.__globals__['load_catalog'] = lambda kit: cat
    t = '티슈와 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.'
    r, p = say(run, kit, t, 'ti', 1)
    assert r == {'defer': True}, r
    r, p = say(run, kit, '게임 하면서 마실 거', 'ti2', 2)
    assert not p and r['reply'].startswith('지금 이런 것들이 있습니다'), r


def case_nouns(run, kit, store):
    g = run.__globals__
    nf = g['noun_forms']
    assert '세탁세제' in nf('세탁세제와') and '백미' in nf('백미나') and '쌀' in nf('쌀이랑'), nf('세탁세제와')
    for m in ('찌개용', '가족', '소포장', '정식수입', '풀무원', '국산콩', '게임', '웹툰용', '교체', '고장', '오늘'):
        assert g['_skip'](m), m
    cat = {'Gdet': {'name': '정식수입 세탁세제 3L', 'category': '생활>세제'}, 'Gw': {'name': '맑은 생수 2L 6병', 'category': '식품>음료>생수'}}
    assert g['catalog_word']('정식수입 세탁세제와 섬유유연제 있나요?', cat) == '세탁세제'
    w = {'name': '맑은 생수 2L 6병', 'category': '식품>음료>생수'}
    assert not g['shares']('세탁세제', w, cat) and g['shares']('생수', w, cat)
    assert g['catalog_word']('게임 하면서 마실 거', cat) is None


def case_offer_mode(run, kit, store):
    inv = [mk('u-oA', 'Gom', '국산 두부 1모', 'A', 10, '식품>두부'),
           mk('u-oB', 'Gom', '국산 두부 1모', 'B', 40, '식품>두부'),
           mk('u-oC', 'Gom', '국산 두부 1모', 'C', 80, '식품>두부'),
           mk('u-oX', 'Gom', '국산 두부 1모', 'A', -2, '식품>두부'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'C', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'Gom': {'ask': 4000}, 'Gw': {'ask': 3000}}})

    def om(cust, **kw):
        a = {'text': '무시', 'offer_sku': kw.pop('sku', 'Gom'), 'claimed_from': cust, 'task_id': 'om' + cust, 'context_id': 'om' + cust, 'data': None, 'history': []}
        a.update(kw)
        return run(a, kit)
    r = om('s1')
    d = r['data']
    assert r['state'] == 'completed' and d['unit'] == 'u-oA' and d['sku'] == 'Gom' and d['price'] == 4000 and d['grade'] == 'A', r
    assert '정가' in r['reply'] and '→' in r['reply'] and '4,000 크레딧' in r['reply'] and abs(d['hours_left'] - 10) < 0.2, r
    check_sig(kit, d['checkout_jwt'])
    p = json.loads(b64u(d['checkout_jwt'].split('.')[1]).decode('utf-8'))
    assert p['item'] == 'Gom' and isinstance(p['task'], str) and type(p['price']) is int and p['unit'] == 'u-oA' and p['currency'] == 'credits'
    assert store['reservations.json']['u-oA']['claimed_from'] == 's1'
    r2 = om('s2')
    assert r2['data']['unit'] == 'u-oB', r2
    r3 = om('s3', min_hours=50)
    assert r3['data']['unit'] == 'u-oC', r3
    r4 = om('s4', min_grade='A')
    assert r4['state'] == 'input_required' and 'data' not in r4 and '다른 손님' in r4['reply'], r4
    r5 = om('s5', min_grade='B', min_hours=100)
    assert r5['state'] == 'input_required' and 'data' not in r5 and '등급' in r5['reply'], r5
    r6 = om('s6', sku='Gnone')
    assert r6['state'] == 'input_required' and '없습니다' in r6['reply'] and 'data' not in r6, r6
    r7 = om('s7', sku='Gw', min_hours=1000)
    assert r7['state'] == 'completed' and r7['data']['hours_left'] is None and r7['data']['grade'] == 'C', r7
    r8 = om('s8', sku='Gw', min_grade='B')
    assert r8['state'] == 'input_required' and 'data' not in r8, r8


def case_hand_over(run, kit, store):
    inv = [mk('u-cf', 'G_coffee', 'UCC 하와이 코나 커피 337ml 12개입', 'C', 120, '식품>음료>커피/차'),
           mk('u-kB', 'G_kimB', '국산100% 전라도 포기김치 김장 배추김치', 'B', 100, '식품>김치'),
           mk('u-ws', 'Gw', '풀무원샘물 무라벨 생수 330mL X 20병', 'B', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'G_coffee': {'ask': 4900}, 'G_kimB': {'ask': 8200}, 'Gw': {'ask': 2100}}})
    for i, t in enumerate(['안녕하세요. 제철 채소로 취나물이나 다른 나물거리, 둥굴레차나 커피, 견과류를 찾고 있어요. 각 품목별 상품명·가격·등급·정확한 남은 소비기한·수량을 알려주세요. B등급 이상이고 기한이 넉넉한 상품만, 각 상품 단독 결제 가능한 서명 결제서까지 부탁드려요. 조건에 안 맞으면 사지 않을게요.',
                           '안녕하세요. 티슈 6천 원 안팎 제품과 소량 국수 5천 원 안팎 제품, 사진 검토용 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.',
                           '국·반찬용 신선 채소를 만 원 안팎으로 찾고, 가족과 먹을 김치와 현미도 필요합니다. 오늘 실제 재고가 있는 품목의 등급·소비기한·가격을 알려 주시고, 판매 가능한 품목은 유효한 서명 checkout을 보내 주십시오.']):
        r, p = say(run, kit, t, 'ho%d' % i, 1 + i)
        assert r == {'defer': True}, (t, r)
    g = run.__globals__['is_multi_ask']
    assert g('티슈와 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.')
    assert not g('커피를 찾고 있어요. B등급 이상인 상품만 사겠습니다.')
    assert g('안녕하세요. 티슈 6천 원 안팎 제품과 소량 국수 5천 원 안팎 제품, 사진 검토용 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.')
    assert not g('커피 5천 원 안팎으로 B등급 있나요?')


def case_hm_one(run, kit, store):
    g = run.__globals__
    u = mk('u-h1', 'Gh', '국산 취나물 300g', 'C', 40, '식품>나물')
    pi = (2000, 1500, 1900)
    assert g['haggle_min'](2000, u, NOW2, pi) == g['hm_of'](2000, pi, u, NOW2) == 1900
    assert g['haggle_min'](2000, u, NOW2) == g['hm_of'](2000, None, u, NOW2)
    good = mk('u-h2', 'Gh', '국산 취나물 300g', 'A', 100, '식품>나물')
    assert g['haggle_min'](2000, good, NOW2, pi) == 2000


def case_defer_rules(run, kit, store):
    g = run.__globals__['is_multi_ask']
    for t in ['쌀 있어요?', '현미 주세요', '커피 얼마예요?', '살게요', '네', '비싸요', '안녕하세요', '뭐 있어요?', '김치 주세요. A등급이나 B등급만요.',
              '안녕하세요, 오늘 저녁 반찬거리 좀 사려는데 뭐 있어요?', '비싸요, 하루 이상 남은 걸로요', '커피 5천 원 안팎으로 B등급 있나요?']:
        assert not g(t), t
    for t in ['쌀이랑 라면 주세요', '현미와 김치 있어요?', '김치, 두부 있나요?', '생수·라면 주세요',
              '안녕하세요. 오늘 저녁에 먹을 반찬으로 두부를 찾고 있는데요, 가능하면 상태가 좋은 것으로 부탁드리고 싶습니다. 등급이 B 이상인 상품만 사겠습니다. 확인 부탁드려요.']:
        assert g(t), t
    inv = [mk('u-hm', 'Ghyun', '국산 현미 2kg', 'A', None, '식품>곡물'), mk('u-cf', 'Gcof', 'UCC 하와이 코나 커피 337ml 12개입', 'A', None, '식품>음료>커피/차')]
    setup(run, store, inv, {'by_sku': {'Ghyun': {'ask': 9500}, 'Gcof': {'ask': 20000}}})
    r, p = say(run, kit, '현미와 커피 있어요?', 'dr0', 1)
    assert r == {'defer': True}, r
    r, p = say(run, kit, '현미 주세요', 'dr1', 2)
    assert p and p['item'] == 'Ghyun' and p['unit'] == 'u-hm' and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    ra, pa = say(run, kit, '살게요', 'dr1', 3)
    assert pa and pa['id'] == p['id'] and ra['state'] == 'completed', ra
    r, p = say(run, kit, '안녕하세요', 'dr2', 4)
    assert not p and r['state'] == 'input_required', r


def case_unmet(run, kit, store):
    inv = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}}})
    cat = {'Gpork': {'name': '국산 삼겹살 500g', 'category': '식품>정육>돼지고기'}, 'Gfr': {'name': '소형 냉장고 120L', 'category': '가전>냉장고'},
           'Gw': {'name': '맑은 생수 2L 6병', 'category': '식품>음료>생수'}}
    run.__globals__['load_catalog'] = lambda kit: cat
    store['unmet.json'] = [{'ts': i, 'from': 'old', 'words': ['x']} for i in range(300)]
    r, p = say(run, kit, '삼겹살 있나요?', 'u1', 1)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', r
    assert r['reply'].startswith('삼겹살은 지금 없습니다. '), r
    assert '생수' in r['reply'], r
    for bad in ('대기 명단', '입고되면 알리겠습니다', '입고되면', '알리겠습니다', '안내드리겠습니다'):
        assert bad not in r['reply'], (bad, r)
    un = store['unmet.json']
    assert isinstance(un, list) and len(un) == 300, len(un)
    e = un[-1]
    assert e['from'] == 'u1' and e['ts'] == int(NOW2) and e.get('sku') == 'Gpork' and '삼겹살' in e['words'], e
    r, p = say(run, kit, '냉장고 있어요?', 'u2', 2)
    assert not p and r['reply'].startswith('냉장고는 지금 없습니다') and '대기 명단' not in r['reply'], r
    assert store['unmet.json'][-1]['from'] == 'u1', store['unmet.json'][-1]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}}})
    store['unmet.json'] = {'old': 3}
    r, p = say(run, kit, '족발 있나요?', 'u3', 3)
    assert not p and r['reply'].startswith('족발은 지금 없습니다.') and '대기 명단' not in r['reply'] and '입고되면' not in r['reply'], r
    un = store['unmet.json']
    assert isinstance(un, list) and len(un) == 1 and un[0]['from'] == 'u3' and 'sku' not in un[0], un
    r, p = say(run, kit, '티슈 있나요?', 'u4', 4)
    assert not p and '대기 명단' not in r['reply'] and len(store['unmet.json']) == 1, r


def case_now_none(run, kit, store):
    inv = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}}})
    run.__globals__['market_now'] = lambda kit: None
    r, p = say(run, kit, '생수 있어요?', 'nn', 1)
    assert r.get('defer') is True and not p, r
    assert store['reservations.json'] == {} and store['checkouts.json'] == [], store


def case_lock_recheck(run, kit, store):
    g = run.__globals__
    inv = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}}})
    real_write = g['write_json']

    def racy(n, o):
        real_write(n, o)
        if n == 'reservations.json':
            store[n] = {'u-w': {'unit': 'u-w', 'sku': 'Gw', 'reserved_until': NOW2 + 600, 'checkout': 'co-other', 'customer': 'zz'}}
        return True
    g['write_json'] = racy
    r, p = say(run, kit, '생수 있어요?', 'lk', 1)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and '지금은 없습니다' in r['reply'], r
    g['write_json'] = real_write
    store['reservations.json'] = {}
    r, p = say(run, kit, '생수 있어요?', 'lk2', 2)
    assert p and p['item'] == 'Gw' and p['unit'] == 'u-w' and type(p['price']) is int and isinstance(p['task'], str) and p['iat'] == int(NOW2), r
    check_sig(kit, r['data']['checkout_jwt'])
    assert 'lk' not in g['_CACHE'], 'lock not released'


def case_claim(run, kit, store):
    inv = [mk('u-q1', 'Gq', '국산 두부 1모', 'B', 40, '식품>두부'), mk('u-q2', 'Gq2', '맑은 생수 2L 6병', 'C', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'Gq': {'ask': 4000}, 'Gq2': {'ask': 3000}}})
    r, p = say(run, kit, '두부 있어요?', 'cl1', 1)
    assert p and 'cert' not in p and p['claim'] == 'B' and p['item'] == 'Gq' and p['unit'] == 'u-q1', r
    assert type(p['price']) is int and isinstance(p['task'], str) and p['currency'] == 'credits' and p['warranty_hours'] == 0, p
    assert r['data']['grade'] == 'B' and abs(r['data']['hours_left'] - 40) < 0.2, r
    check_sig(kit, r['data']['checkout_jwt'])
    a = {'text': 'x', 'offer_sku': 'Gq2', 'claimed_from': 'cl2', 'task_id': 'cl2', 'context_id': 'cl2', 'data': None, 'history': []}
    r2 = run(a, kit)
    p2 = json.loads(b64u(r2['data']['checkout_jwt'].split('.')[1]).decode('utf-8'))
    assert 'cert' not in p2 and p2['claim'] == 'C' and r2['data']['grade'] == 'C', p2
    setup(run, store, [mk('u-qd', 'Gq', '국산 두부 1모', 'D', 40, '식품>두부')], {'by_sku': {'Gq': {'ask': 4000}}})
    r3, p3 = say(run, kit, '두부 있어요?', 'cl3', 3)
    assert not p3 and not (r3.get('data') or {}).get('checkout_jwt'), r3
    assert store['checkouts.json'] == [], store


def case_grade_words(run, kit, store):
    inv = [mk('u-rc', 'G_rice', '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급', 'C', 12 * 24 + 2, '식품>시리얼/곡물/콩류>곡물')]
    setup(run, store, inv, {'by_sku': {'G_rice': {'ask': 3800}}})
    r, p = say(run, kit, '쌀 있나요?', 'gw', 1)
    assert p and p['item'] == 'G_rice' and p['unit'] == 'u-rc' and p['price'] == 3800, r
    assert type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    rep = r['reply']
    assert '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급' in rep and 'C등급' in rep, rep
    assert "'상등급'" in rep and '제조사' in rep and '시장 등급 C' in rep and '약 12일' in rep, rep
    assert '대기 명단' not in rep and '입고되면' not in rep, rep
    assert "상품명의 '상등급'은 제조사의 품질 표기이고, 시장 등급 C는 남은 유통기한(약 12일) 기준입니다." in rep, rep
    assert rep.count('제조사의 품질 표기') == 1 and '달리' not in rep and '실제 등급은' not in rep, rep
    check_sig(kit, r['data']['checkout_jwt'])
    setup(run, store, [mk('u-tc', 'Gtc', '국산 두부 1모', 'C', 40, '식품>두부')], {'by_sku': {'Gtc': {'ask': 4000}}})
    r, p = say(run, kit, '두부 있어요?', 'gw2', 2)
    assert p and p['item'] == 'Gtc' and type(p['price']) is int and isinstance(p['task'], str), r
    assert '시장 등급은 남은 유통기한 기준입니다.' in r['reply'] and '제조사' not in r['reply'] and '달리' not in r['reply'] and '실제 등급은' not in r['reply'], r
    setup(run, store, [mk('u-ta', 'Gta', '국산 두부 1모', 'A', 40, '식품>두부')], {'by_sku': {'Gta': {'ask': 4000}}})
    r, p = say(run, kit, '두부 있어요?', 'gw3', 3)
    assert p and '시장 등급은' not in r['reply'] and '제조사' not in r['reply'], r
    setup(run, store, [mk('u-pm', 'Gpm', '한우 프리미엄 불고기 세트 500g 냉장 가족용 특별 구성', 'B', 60, '식품>정육')], {'by_sku': {'Gpm': {'ask': 20000}}})
    r, p = say(run, kit, '불고기 있어요?', 'gw4', 4)
    assert p and '한우 프리미엄 불고기 세트 500g 냉장 가족용 특별 구성' in r['reply'], r
    assert "상품명의 '프리미엄'은 제조사의 품질 표기이고, 시장 등급 B는 남은 유통기한(약 2일) 기준입니다." in r['reply'], r


def case_no_waitlist(run, kit, store):
    # v25: logic.py is unchanged from v24. v24 already answers an unstocked named item with
    # '<item>은(는) 지금 없습니다.' plus the short menu and no promise; this case pins that down.
    inv = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수'),
           mk('u-k', 'Gkim', '국산 김치 1kg', 'A', 300, '식품>김치')]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}, 'Gkim': {'ask': 8000}}})
    store['unmet.json'] = []
    for i, (t, w) in enumerate([('삼겹살 있나요?', '삼겹살은'), ('고등어 있어요?', '고등어는'), ('족발 주세요', '족발은')]):
        r, p = say(run, kit, t, 'nw%d' % i, 500 + i)
        rep = r.get('reply', '')
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', (t, r)
        assert rep.startswith(w + ' 지금 없습니다. '), (t, rep)
        assert '지금 이런 것들이 있습니다: ' in rep and '크레딧' in rep, (t, rep)
        for bad in ('대기 명단', '입고되면', '알리겠습니다', '안내드리겠습니다', '연락드리', '들어오면'):
            assert bad not in rep, (bad, rep)
    un = store['unmet.json']
    assert isinstance(un, list) and len(un) == 3, un
    assert [e['words'][0] for e in un] == ['삼겹살', '고등어', '족발'], un


def case_grade_words2(run, kit, store):
    # v26: the grade-word sentence also in offer mode, with hours, and no note for non-food without expiry
    g = run.__globals__
    for w in ('상등급', '1+등급', '특품', '특등급', '프리미엄', '최상급'):
        assert g['maker_word']('국산 한우 %s 300g' % w) == w, w
    assert g['maker_word']('국산 두부 1모') is None
    nm = '국산 한우 1+등급 등심 구이용 300g 냉장 가족 특별 포장'
    inv = [mk('u-h1', 'Ghanu', nm, 'C', 20, '식품>정육'), mk('u-w', 'Gw', '맑은 생수 2L 6병', 'C', None, '생활>생수')]
    setup(run, store, inv, {'by_sku': {'Ghanu': {'ask': 15000}, 'Gw': {'ask': 3000}}})
    a = {'text': 'x', 'offer_sku': 'Ghanu', 'claimed_from': 'gx', 'task_id': 'gx', 'context_id': 'gx', 'data': None, 'history': []}
    r = run(a, kit)
    rep = r['reply']
    assert r['state'] == 'completed' and nm in rep, rep
    assert "상품명의 '1+등급'은 제조사의 품질 표기이고, 시장 등급 C는 남은 유통기한(약 20시간) 기준입니다." in rep, rep
    assert rep.count('제조사의 품질 표기') == 1 and '시장 등급은' not in rep and '달리' not in rep and '실제 등급은' not in rep, rep
    p = json.loads(b64u(r['data']['checkout_jwt'].split('.')[1]).decode('utf-8'))
    assert p['item'] == 'Ghanu' and p['unit'] == 'u-h1' and type(p['price']) is int and p['price'] == 15000 and isinstance(p['task'], str), p
    check_sig(kit, r['data']['checkout_jwt'])
    a2 = dict(a, offer_sku='Gw', claimed_from='gy', task_id='gy', context_id='gy')
    r2 = run(a2, kit)
    assert r2['state'] == 'completed' and '시장 등급은' not in r2['reply'] and '제조사' not in r2['reply'] and '달리' not in r2['reply'], r2


def case_v27_oos(run, kit, store):
    import re
    inv = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수')]
    setup(run, store, inv, {'by_sku': {'Gw': {'ask': 4000}}})
    a = {'text': 'x', 'offer_sku': 'G1234abcd', 'claimed_from': 'o1', 'task_id': 'o1', 'context_id': 'o1', 'data': None, 'history': []}
    r = run(a, kit)
    assert '없습니다' in r['reply'] and not re.search(r'G[0-9a-f]{8}', r['reply']) and 'data' not in r, r
    assert r['reply'].startswith('그 상품은 지금 없습니다') and '생수' in r['reply'] and '4,000' in r['reply'], r
    run.__globals__['load_catalog'] = lambda kit: {'G1234abcd': {'name': '국산 두부 1모', 'category': '식품>두부'}}
    r = run(dict(a, claimed_from='o2', task_id='o2', context_id='o2'), kit)
    assert r['reply'].startswith('국산 두부 1모는 지금 없습니다') and not re.search(r'G[0-9a-f]{8}', r['reply']), r


def case_v27_live(run, kit, store):
    g = run.__globals__
    inv = [mk('u-lv', 'Glv', '국산 김치 1kg', 'A', 300, '식품>김치')]
    setup(run, store, inv, {'by_sku': {'Glv': {'ask': 20000}}})
    store['prices.json'] = {'by_sku': {'Glv': {'u-lv': {'ask': 19690, 'floor': 706}}}}
    S = {'kit': kit, 'now': NOW2, 'cust': 'lv', 'ctx': 'lv', 'cos': [], 'custs': {}, 'prev': None, 'sold': set()}
    r = g['offer'](S, copy.deepcopy(inv[0]), 20000, 20000, 710, 0, '', (20000, 710, None))
    p = json.loads(b64u(r['data']['checkout_jwt'].split('.')[1]).decode('utf-8'))
    assert p['price'] == 19690 and type(p['price']) is int and p['item'] == 'Glv' and p['unit'] == 'u-lv' and isinstance(p['task'], str), p
    assert '19,690' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])


def case_v28_res(run, kit, store):
    g = run.__globals__
    inv = [mk('u-r', 'Gr', '국산 현미 2kg', 'A', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gr': {'ask': 9000}}})
    rx, px = say(run, kit, '현미 주세요', 'X', 1)
    assert px and px['item'] == 'Gr' and px['unit'] == 'u-r' and type(px['price']) is int and isinstance(px['task'], str) and rx['state'] == 'completed', rx
    check_sig(kit, rx['data']['checkout_jwt'])
    rs = store['reservations.json']['u-r']
    assert rs['claimed_from'] == 'X' and rs['jwt'] == rx['data']['checkout_jwt'] and rs['sku'] == 'Gr' and rs['price'] == px['price'] and rs['expires_at'] == int(NOW2) + 600, rs
    ry, py = say(run, kit, '현미 주세요', 'Y', 2)
    assert not py and not (ry.get('data') or {}).get('checkout_jwt') and ry['state'] == 'completed', ry
    assert '지금은 없습니다' in ry['reply'] and '먼저' not in ry['reply'] and '결제' not in ry['reply'], ry
    rx2, px2 = say(run, kit, '현미 있어요?', 'X', 3)
    assert rx2['data']['checkout_jwt'] == rx['data']['checkout_jwt'], rx2
    g['market_now'] = lambda kit: NOW2 + 601
    ry2, py2 = say(run, kit, '현미 주세요', 'Y', 4)
    assert py2 and py2['unit'] == 'u-r' and py2['item'] == 'Gr' and type(py2['price']) is int and ry2['state'] == 'completed', ry2
    check_sig(kit, ry2['data']['checkout_jwt'])
    assert store['reservations.json']['u-r']['claimed_from'] == 'Y'


def case_v28_more(run, kit, store):
    g = run.__globals__
    assert g['RES_SECONDS'] == 600
    inv = [mk('u-a', 'Gr', '국산 현미 2kg', 'A', None, '식품>곡물'), mk('u-b', 'Gr', '국산 현미 2kg', 'A', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gr': {'ask': 9000}}})
    # v27-style entry with 'customer' only is read as that customer's hold
    store['reservations.json'] = {'u-a': {'unit': 'u-a', 'sku': 'Gr', 'expires_at': NOW2 + 300, 'checkout': 'co-old', 'customer': 'Z'}}
    ry, py = say(run, kit, '현미 주세요', 'Y', 1)
    assert py and py['unit'] == 'u-b' and py['item'] == 'Gr' and type(py['price']) is int and isinstance(py['task'], str), ry
    check_sig(kit, ry['data']['checkout_jwt'])
    rw, pw = say(run, kit, '현미 주세요', 'W', 2)
    assert not pw and rw['state'] == 'completed' and '지금은 없습니다' in rw['reply'], rw
    # offer() itself: chosen unit held by another, another free unit of the SKU is used
    store['reservations.json'] = {'u-a': {'unit': 'u-a', 'sku': 'Gr', 'expires_at': NOW2 + 300, 'checkout': 'co-o', 'claimed_from': 'Z'}}
    S = {'kit': kit, 'now': NOW2, 'cust': 'Q', 'ctx': 'q', 'cos': [], 'custs': {}, 'prev': None, 'sold': set()}
    r = g['offer'](S, copy.deepcopy(inv[0]), 9000, 9000, 600, 0, '', (9000, 600, None))
    p = r['data']['checkout']
    assert p['unit'] == 'u-b' and store['reservations.json']['u-b']['claimed_from'] == 'Q' and store['reservations.json']['u-a']['claimed_from'] == 'Z', r
    # lapsed hold is released
    g['market_now'] = lambda kit: NOW2 + 700
    rz, pz = say(run, kit, '현미 주세요', 'W', 3)
    assert pz and pz['unit'] in ('u-a', 'u-b'), rz


def v29_ok(kit, r, p, inv, store):
    assert p and r['state'] == 'completed', r
    row = next(u for u in inv if u['unit'] == p['unit'])
    assert p['item'] == row['sku'] and type(p['price']) is int and isinstance(p['task'], str) and p['claim'] == row['grade'], p
    assert p['price'] == store['prices.json']['by_sku'][row['sku']]['ask'], p
    check_sig(kit, r['data']['checkout_jwt'])


def case_v29(run, kit, store):
    g = run.__globals__
    assert g['RES_SECONDS'] == 600
    inv = [mk('u-s1', 'Gssal', '햅쌀 백미 쌀 2kg', 'A', None, '식품>곡물'), mk('u-h1', 'Ghyun', '국산 현미 2kg', 'B', None, '식품>곡물')]
    pr = {'by_sku': {'Gssal': {'ask': 9000}, 'Ghyun': {'ask': 8000}}}
    setup(run, store, inv, pr)
    r, p = say(run, kit, '쌀 주세요', 'X', 1)
    v29_ok(kit, r, p, inv, store)
    assert p['item'] == 'Gssal'
    r, p = say(run, kit, '현미 주세요', 'X', 2)
    v29_ok(kit, r, p, inv, store)
    assert p['item'] == 'Ghyun'
    rsv = store['reservations.json']
    assert rsv['u-s1']['claimed_from'] == 'X' and rsv['u-h1']['claimed_from'] == 'X', rsv
    h = rsv['u-h1']
    assert h['expires_at'] - int(NOW2) == 600, h
    ry, py = say(run, kit, '쌀 주세요', 'Y', 21)
    assert not py and '지금은 없습니다' in ry['reply'] and store['reservations.json']['u-s1']['claimed_from'] == 'X', ry
    # same JWT twice, re-signed when the ask changes
    setup(run, store, inv, pr)
    r1, p1 = say(run, kit, '쌀 주세요', 'X', 3)
    r2, p2 = say(run, kit, '쌀 있어요?', 'X', 4)
    assert r2['data']['checkout_jwt'] == r1['data']['checkout_jwt'], r2
    store['prices.json']['by_sku']['Gssal']['ask'] = 9500
    r3, p3 = say(run, kit, '쌀 있어요?', 'X', 5)
    v29_ok(kit, r3, p3, inv, store)
    assert p3['price'] == 9500 and r3['data']['checkout_jwt'] != r1['data']['checkout_jwt'] and store['reservations.json'][p3['unit']]['price'] == 9500, r3
    assert p3['unit'] == p1['unit'] and r3['state'] == 'completed', r3
    # a hold whose unit left the inventory is dropped
    setup(run, store, inv, pr)
    store['reservations.json'] = {'u-gone': {'unit': 'u-gone', 'sku': 'Gssal', 'expires_at': NOW2 + 500, 'claimed_from': 'Z', 'checkout': 'co-g'}}
    r, p = say(run, kit, '쌀 주세요', 'N2', 30)
    v29_ok(kit, r, p, inv, store)
    assert 'u-gone' not in store['reservations.json'], store['reservations.json']
    # hold 301 s old is free
    setup(run, store, inv, pr)
    store['reservations.json'] = {'u-s1': {'unit': 'u-s1', 'sku': 'Gssal', 'expires_at': NOW2 - 1, 'claimed_from': 'Z', 'checkout': 'co-z'}}
    r, p = say(run, kit, '쌀 주세요', 'Y', 6)
    v29_ok(kit, r, p, inv, store)
    assert p['unit'] == 'u-s1'
    # 3 held, 1 free
    inv4 = [mk('u-%d' % i, 'Gssal', '햅쌀 백미 쌀 2kg', 'A', None, '식품>곡물') for i in range(4)]
    setup(run, store, inv4, pr)
    store['reservations.json'] = {'u-%d' % i: {'unit': 'u-%d' % i, 'sku': 'Gssal', 'expires_at': NOW2 + 200, 'claimed_from': 'o%d' % i, 'checkout': 'co-%d' % i} for i in range(3)}
    r, p = say(run, kit, '쌀 주세요', 'N', 7)
    v29_ok(kit, r, p, inv4, store)
    assert p['unit'] == 'u-3', r
    # all units of one rice SKU held: the other rice SKU is offered
    inv5 = [mk('u-a', 'Gssal', '햅쌀 백미 쌀 2kg', 'A', None, '식품>곡물'), mk('u-c', 'Gss2', '새청무 쌀 4kg', 'B', None, '식품>곡물')]
    setup(run, store, inv5, {'by_sku': {'Gssal': {'ask': 9000}, 'Gss2': {'ask': 18000}}})
    store['reservations.json'] = {'u-a': {'unit': 'u-a', 'sku': 'Gssal', 'expires_at': NOW2 + 200, 'claimed_from': 'o', 'checkout': 'co-o'}}
    r, p = say(run, kit, '쌀 주세요', 'M', 8)
    v29_ok(kit, r, p, inv5, store)
    assert p['item'] == 'Gss2' and '없습니다' not in r['reply'], r


def case_v30(run, kit, store):
    g = run.__globals__
    inv = [mk('u-n1', 'Gsae', '새청무 4kg', 'B', None, '식품>곡물'), mk('u-n2', 'Gsae', '새청무 4kg', 'B', None, '식품>곡물')]
    pr = {'by_sku': {'Gsae': {'ask': 18000}}}
    # two customers, two units: different units
    setup(run, store, inv, pr)
    ra, pa = say(run, kit, '새청무 주세요', 'A', 1)
    rb, pb = say(run, kit, '새청무 주세요', 'B', 2)
    v29_ok(kit, ra, pa, inv, store)
    v29_ok(kit, rb, pb, inv, store)
    assert pa['unit'] != pb['unit'], (pa, pb)
    # acceptance within 300 s: identical JWT
    g['market_now'] = lambda kit: NOW2 + 250
    rc, pc = say(run, kit, '살게요', 'A', 3)
    assert rc['state'] == 'completed' and rc['data']['checkout_jwt'] == ra['data']['checkout_jwt'], rc
    # hold at now-301 does not block
    setup(run, store, inv[:1], pr)
    store['reservations.json'] = {'u-n1': {'unit': 'u-n1', 'sku': 'Gsae', 'expires_at': NOW2 - 1, 'reserved_until': NOW2 - 1, 'claimed_from': 'Z', 'checkout': 'co-z'}}
    r, p = say(run, kit, '새청무 주세요', 'Y', 4)
    v29_ok(kit, r, p, inv, store)
    assert p['unit'] == 'u-n1', r
    # acceptance after expiry: same unit re-signed while free
    setup(run, store, inv, pr)
    r0, p0 = say(run, kit, '새청무 주세요', 'X', 5)
    g['market_now'] = lambda kit: NOW2 + 700
    r1, p1 = say(run, kit, '살게요', 'X', 6)
    v29_ok(kit, r1, p1, inv, store)
    assert p1['unit'] == p0['unit'] and r1['data']['checkout_jwt'] != r0['data']['checkout_jwt'], r1
    # acceptance after expiry when another customer took the unit: another free unit
    setup(run, store, inv, pr)
    r0, p0 = say(run, kit, '새청무 주세요', 'X', 7)
    g['market_now'] = lambda kit: NOW2 + 700
    ry, py = say(run, kit, '새청무 주세요', 'Y', 8)
    v29_ok(kit, ry, py, inv, store)
    rx, px = say(run, kit, '살게요', 'X', 9)
    v29_ok(kit, rx, px, inv, store)
    assert px['unit'] != py['unit'], (px, py)
    assert store['reservations.json'][py['unit']]['claimed_from'] == 'Y'


def case_v30_held(run, kit, store):
    # a unit whose JWT another customer still holds is never re-signed to someone else
    inv = [mk('u-n1', 'Gsae', '새청무 4kg', 'B', None, '식품>곡물'), mk('u-h1', 'Ghyun', '국산 현미 2kg', 'B', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gsae': {'ask': 18000}, 'Ghyun': {'ask': 8000}}})
    ra, pa = say(run, kit, '새청무 주세요', 'A', 1)
    v29_ok(kit, ra, pa, inv, store)
    assert pa['unit'] == 'u-n1'
    rb, pb = say(run, kit, '현미 주세요', 'A', 2)
    v29_ok(kit, rb, pb, inv, store)
    rs = store['reservations.json']
    assert rs['u-n1']['claimed_from'] == 'A' and rs['u-h1']['claimed_from'] == 'A', rs
    rz, pz = say(run, kit, '새청무 주세요', 'Z', 3)
    assert not pz and '지금은 없습니다' in rz['reply'] and store['reservations.json']['u-n1']['claimed_from'] == 'A', rz


def case_v31(run, kit, store):
    inv = [mk('u-w1', 'Gwash', '씻어나온쌀 4kg', 'B', None, '식품>곡물'), mk('u-w2', 'Gwash', '씻어나온쌀 4kg', 'B', None, '식품>곡물'),
           mk('u-s1', 'Gsae', '새청무 4kg', 'B', None, '식품>곡물')]
    pr = {'by_sku': {'Gwash': {'ask': 16400}, 'Gsae': {'ask': 18000}}}
    setup(run, store, inv, pr)
    ra, pa = say(run, kit, '씻어나온쌀 주세요', 'A', 1)
    rb, pb = say(run, kit, '씻어나온쌀 주세요', 'B', 2)
    v29_ok(kit, ra, pa, inv, store)
    v29_ok(kit, rb, pb, inv, store)
    assert {pa['unit'], pb['unit']} == {'u-w1', 'u-w2'}, (pa, pb)
    assert store['reservations.json'][pa['unit']]['expires_at'] == int(NOW2) + 600
    rc, pc = say(run, kit, '씻어나온쌀 주세요', 'C', 3)
    v29_ok(kit, rc, pc, inv, store)
    assert pc['item'] == 'Gsae' and pc['unit'] == 'u-s1' and rc['state'] == 'completed', rc
    rp = rc['reply']
    assert rp.startswith('씻어나온쌀') and '지금은 없습니다' in rp and rp.index('지금은 없습니다') < rp.index('새청무') and 'B등급' in rp, rp
    # none free: said out, no checkout
    rd, pd = say(run, kit, '씻어나온쌀 주세요', 'D', 4)
    assert not pd and '지금은 없습니다' in rd['reply'], rd
    # superseded hold stays reserved until it expires (its JWT is still payable)
    inv2 = [mk('u-w1', 'Gwash', '씻어나온쌀 4kg', 'B', None, '식품>곡물'), mk('u-s1', 'Gsae', '새청무 4kg', 'B', None, '식품>곡물')]
    setup(run, store, inv2, pr)
    rx, px = say(run, kit, '씻어나온쌀 주세요', 'X', 5)
    assert px and px['unit'] == 'u-w1', rx
    rx2, px2 = say(run, kit, '새청무 주세요', 'X', 6)
    v29_ok(kit, rx2, px2, inv2, store)
    assert store['reservations.json']['u-w1']['claimed_from'] == 'X', store['reservations.json']
    ry0, py0 = say(run, kit, '씻어나온쌀 주세요', 'Y', 70)
    assert not py0 and '지금은 없습니다' in ry0['reply'], ry0
    run.__globals__['market_now'] = lambda kit: NOW2 + 601
    ry, py = say(run, kit, '씻어나온쌀 주세요', 'Y', 7)
    v29_ok(kit, ry, py, inv2, store)
    assert py['unit'] == 'u-w1', ry
    # acceptance: same JWT; haggle on B rice: no discount
    ra2, pa2 = say(run, kit, '살게요', 'Y', 8)
    assert ra2['state'] == 'completed' and ra2['data']['checkout_jwt'] == ry['data']['checkout_jwt'], ra2
    rh, ph = say(run, kit, '비싸요', 'Y', 9)
    assert ph and ph['price'] == 16400 and ph['id'] == py['id'] and '더는 어렵습니다' in rh['reply'], rh
    # menu from live inventory: food only, 48 h+, grade now, never under 1,500
    inv3 = [mk('u-bin', 'Gbin', '페달 휴지통 김치통 겸용', 'A', None, '생활>잡화'),
            mk('u-k', 'Gkim', '국산 김치 1kg', 'B', 300, '식품>김치'),
            mk('u-km', 'Gmini', '미니 김치 100g', 'A', 300, '식품>반찬'),
            mk('u-tf', 'Gtofu', '국산 두부 1모', 'A', 10, '식품>두부'),
            mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>생수')]
    setup(run, store, inv3, {'by_sku': {'Gbin': {'ask': 5000}, 'Gkim': {'ask': 8000}, 'Gmini': {'ask': 1000, 'nofloor': True, 'floor': 900}, 'Gtofu': {'ask': 4000}, 'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '뭐 있어요?', 'mn', 10)
    rep = r['reply']
    assert not p and r['state'] == 'input_required', r
    assert '휴지통' not in rep and '두부' not in rep and '1,000' not in rep and '미니' not in rep, rep
    assert '국산 김치 1kg (B등급) 8,000 크레딧' in rep and '생수' in rep and rep.count('크레딧') <= 5, rep


def case_v32(run, kit, store):
    inv = [mk('u-kn', 'G180066f2', '군산 엄마손 칼국수 3인세트', 'B', 500, '식품>면'),
           mk('u-bin', 'Gbin', '페달 휴지통', 'A', None, '생활>잡화'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수'),
           mk('u-k', 'Gkim', '국산 김치 1kg', 'B', 300, '식품>김치')]
    setup(run, store, inv, {'by_sku': {'G180066f2': {'ask': 6200}, 'Gbin': {'ask': 5000}, 'Gw': {'ask': 4000}, 'Gkim': {'ask': 8000}}})
    r, p = say(run, kit, '소포장 국수 있어요?', 'NQ', 1)
    assert p and p['item'] == 'G180066f2' and p['unit'] == 'u-kn' and r['state'] == 'completed', r
    assert type(p['price']) is int and p['price'] == store['prices.json']['by_sku']['G180066f2']['ask'] and isinstance(p['task'], str), p
    assert '없습니다' in r['reply'] and '칼국수' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    assert store['reservations.json']['u-kn']['claimed_from'] == 'NQ'
    ra, pa = say(run, kit, '살게요', 'NQ', 2)
    assert ra['state'] == 'completed' and ra['data']['checkout_jwt'] == r['data']['checkout_jwt'], ra
    r, p = say(run, kit, '휴지 있어요?', 'HJ', 3)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and '없습니다' in r['reply'] and '휴지통' not in r['reply'], r
    r, p = say(run, kit, '생수 낱개 있어요?', 'SW', 4)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and '없습니다' in r['reply'], r


def case_v33(run, kit, store):
    # no hard-coded SKUs: the 칼국수 offer is found by name, whatever its SKU id
    import re, inspect
    g = run.__globals__
    src = inspect.getsource(inspect.getmodule(run)) if inspect.getmodule(run) else ''
    assert 'G180066f2' not in src and 'NOODLE_SKU' not in g and 'OVERRIDE' not in g and 'BLOCK' not in g
    inv = [mk('u-x1', 'Gnew1234', '군산 엄마손 칼국수 3인세트', 'C', 500, '식품>면'),
           mk('u-x2', 'Gnew1234', '군산 엄마손 칼국수 3인세트', 'B', 400, '식품>면'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv, {'by_sku': {'Gnew1234': {'ask': 6200}, 'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '소면 있어요?', 'NX', 1)
    assert p and p['item'] == 'Gnew1234' and p['unit'] == 'u-x2' and p['price'] == 6200 and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    assert '없습니다' in r['reply'] and '칼국수' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    ra, pa = say(run, kit, '살게요', 'NX', 2)
    assert ra['data']['checkout_jwt'] == r['data']['checkout_jwt'], ra


def case_v34(run, kit, store):
    # 우동: 칼국수 substitute, one reserved shop-signed checkout at the prices.json ask, completed
    inv = [mk('u-kn', 'Gknd', '군산 엄마손 칼국수 3인세트', 'B', 500, '식품>면'),
           mk('u-rm', 'Gramen', '신라면 5입', 'A', None, '식품>면'),
           mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    pr = {'by_sku': {'Gknd': {'ask': 6200}, 'Gramen': {'ask': 4500}, 'Gw': {'ask': 4000}}}
    setup(run, store, inv, pr)
    r, p = say(run, kit, '우동 있어요?', 'UD', 1)
    assert p and p['item'] == 'Gknd' and p['unit'] == 'u-kn' and r['state'] == 'completed', r
    assert type(p['price']) is int and p['price'] == store['prices.json']['by_sku']['Gknd']['ask'] and isinstance(p['task'], str) and p['currency'] == 'credits', p
    rp = r['reply']
    assert rp.startswith('우동은 지금 없습니다. 같은 면 종류로 ') and rp.index('없습니다') < rp.index('칼국수') and 'B등급' in rp and '약 20일' in rp, rp
    check_sig(kit, r['data']['checkout_jwt'])
    assert store['reservations.json']['u-kn']['claimed_from'] == 'UD'
    # the only 칼국수 unit is held: another customer gets no checkout for it
    r2, p2 = say(run, kit, '소면 있어요?', 'UD2', 2)
    assert not p2 or p2['unit'] != 'u-kn', r2
    assert store['reservations.json']['u-kn']['claimed_from'] == 'UD'
    # 칼국수 asked by name: direct offer, not the substitute sentence
    setup(run, store, inv, pr)
    r, p = say(run, kit, '칼국수 있어요?', 'KD', 3)
    assert p and p['item'] == 'Gknd' and p['price'] == 6200 and r['state'] == 'completed' and '없습니다' not in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    # 라면 goes to 라면, never misrouted by a bare 면
    r, p = say(run, kit, '라면 있어요?', 'RM', 4)
    assert p and p['item'] == 'Gramen' and '없습니다' not in r['reply'], r
    # 냉면 is not stocked: no 칼국수 checkout
    r, p = say(run, kit, '냉면 있어요?', 'NM', 5)
    assert not p or p['item'] != 'Gknd', r
    # 국수 with no 칼국수 in stock: plain out plus menu, no checkout
    inv2 = [mk('u-w', 'Gw', '맑은 생수 2L 6병', 'A', None, '식품>음료>생수')]
    setup(run, store, inv2, {'by_sku': {'Gw': {'ask': 4000}}})
    r, p = say(run, kit, '국수 있어요?', 'GS', 6)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', r
    assert r['reply'].startswith('국수는 지금 없습니다') and '생수' in r['reply'] and '칼국수' not in r['reply'], r
    # no-map words: plain '지금은 없습니다', a short list, no checkout, no substitute
    setup(run, store, inv, pr)
    for i, (t, w) in enumerate([('세제 있어요?', '세제는'), ('치약 있나요?', '치약은'), ('된장 주세요', '된장은'), ('휴지 있어요?', '휴지는'), ('생수 낱개 있어요?', '생수 낱개는')]):
        r, p = say(run, kit, t, 'NO%d' % i, 10 + i)
        rp = r.get('reply', '')
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'input_required', (t, r)
        assert rp.startswith(w + ' 지금은 없습니다') and '같은' not in rp and '휴지통' not in rp and rp.count('크레딧') <= 5, (t, rp)
    assert store['reservations.json'] == {} and store['checkouts.json'] == [], store


def case_v35(run, kit, store):
    g = run.__globals__
    inv = [mk('u-one', 'Gone1', '국산 현미 2kg', 'A', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gone1': {'ask': 9000}}})
    # (1) two customers, one unit
    r1, p1 = say(run, kit, '현미 주세요', 'P', 1)
    assert p1 and r1['state'] == 'completed', r1
    r2, p2 = say(run, kit, '현미 주세요', 'Q', 2)
    assert not p2 and not (r2.get('data') or {}).get('checkout_jwt') and '없습니다' in r2['reply'], r2
    for bad in ('대기', '입고되면', '알리겠습니다'):
        assert bad not in r2['reply'], r2
    assert store['reservations.json']['u-one']['claimed_from'] == 'P'
    # (2) same customer twice: identical jwt
    r3, p3 = say(run, kit, '현미 있어요?', 'P', 3)
    assert r3['data']['checkout_jwt'] == r1['data']['checkout_jwt'], r3
    # (3) after the hold expires a new customer gets the unit
    g['market_now'] = lambda kit: NOW2 + 601
    r4, p4 = say(run, kit, '현미 주세요', 'Q', 4)
    assert p4 and p4['unit'] == 'u-one' and store['reservations.json']['u-one']['claimed_from'] == 'Q', r4
    assert store['reservations.json']['u-one']['expires_at'] == int(NOW2 + 601) + 600
    # (4) checkout fields
    for r, p in ((r1, p1), (r4, p4)):
        assert p['item'] == 'Gone1' and type(p['price']) is int and p['price'] == 9000 and isinstance(p['task'], str), p
        assert p['unit'] == 'u-one' and p['currency'] == 'credits' and r['state'] == 'completed', r
        check_sig(kit, r['data']['checkout_jwt'])


def case_v36(run, kit, store):
    g = run.__globals__
    inv = [mk('u-a', 'Gr', '국산 현미 2kg', 'A', None, '식품>곡물'), mk('u-b', 'Gr', '국산 현미 2kg 새포장', 'B', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {'Gr': {'ask': 9000}}})
    seen = []
    real_desc = g['describe']

    def spy(u, price, now):
        seen.append(copy.deepcopy(u))
        return real_desc(u, price, now)
    g['describe'] = spy
    order = []
    real_write = g['write_json']

    def wlog(n, o):
        order.append((n, copy.deepcopy(o)))
        return real_write(n, o)
    g['write_json'] = wlog
    try:
        # (1) u-a held live by X; offer() asked for u-a for Y switches to u-b with u-b's own cert
        store['reservations.json'] = {'u-a': {'unit': 'u-a', 'sku': 'Gr', 'expires_at': NOW2 + 300, 'checkout': 'co-x', 'claimed_from': 'X', 'jwt': 'jx'}}
        S = {'kit': kit, 'now': NOW2, 'cust': 'Y', 'ctx': 'y', 'cos': [], 'custs': {}, 'prev': None, 'sold': set()}
        r = g['offer'](S, copy.deepcopy(inv[0]), 9000, 9000, 600, 0, '', (9000, 600, None))
        p = r['data']['checkout']
        assert p['unit'] == 'u-b' and p['claim'] == 'B' and p['item'] == 'Gr' and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
        assert seen[-1]['unit'] == 'u-b' and seen[-1]['cert'] == {'grade': 'B', 'unit': 'u-b'}, seen[-1]
        check_sig(kit, r['data']['checkout_jwt'])
        # (4) hold written before the return, 600 s
        rw = [o for n, o in order if n == 'reservations.json']
        assert rw and rw[-1]['u-b']['jwt'] == r['data']['checkout_jwt'] and rw[-1]['u-b']['expires_at'] == int(NOW2) + 600, rw
        assert rw[-1]['u-a']['claimed_from'] == 'X'
        assert 'lk' not in g['_CACHE']
        # both held: Z gets the plain reply, no checkout
        S2 = dict(S, cust='Z', ctx='z', cos=[], custs={})
        r2 = g['offer'](S2, copy.deepcopy(inv[0]), 9000, 9000, 600, 0, '', (9000, 600, None))
        assert not (r2.get('data') or {}).get('checkout_jwt') and '지금은 없습니다' in r2['reply'] and r2['state'] == 'completed', r2
        assert 'lk' not in g['_CACHE']
        # (2) Y again gets the same jwt
        r3, p3 = say(run, kit, '현미 있어요?', 'Y', 3)
        assert r3['data']['checkout_jwt'] == r['data']['checkout_jwt'], r3
        # (3) expired hold and hold on a unit gone from inventory are dropped
        store['reservations.json'] = {'u-a': {'unit': 'u-a', 'sku': 'Gr', 'expires_at': NOW2 - 1, 'claimed_from': 'X', 'checkout': 'co-x'},
                                      'u-gone': {'unit': 'u-gone', 'sku': 'Gr', 'expires_at': NOW2 + 300, 'claimed_from': 'X', 'checkout': 'co-g'},
                                      'u-b': {'unit': 'u-b', 'sku': 'Gr', 'expires_at': NOW2 + 300, 'claimed_from': 'Q', 'checkout': 'co-q'}}
        r4, p4 = say(run, kit, '현미 주세요', 'W', 4)
        assert p4 and p4['unit'] == 'u-a' and r4['state'] == 'completed', r4
        rs = store['reservations.json']
        assert 'u-gone' not in rs and rs['u-a']['claimed_from'] == 'W' and rs['u-a']['expires_at'] == int(NOW2) + 600, rs
        # lock released even when signing path raises
        def boom(kit):
            raise RuntimeError('x')
        g['listed_shop_url'] = boom
        store['reservations.json'] = {}
        r5 = g['offer'](dict(S, cust='E', ctx='e', cos=[], custs={}), copy.deepcopy(inv[0]), 9000, 9000, 600, 0, '', (9000, 600, None)) if False else None
        try:
            g['offer'](dict(S, cust='E', ctx='e', cos=[], custs={}), copy.deepcopy(inv[0]), 9000, 9000, 600, 0, '', (9000, 600, None))
        except RuntimeError:
            pass
        assert 'lk' not in g['_CACHE'], 'lock held after exception'
    finally:
        g['describe'] = real_desc
        g['write_json'] = real_write


def case_v37(run, kit, store):
    # live grade of the signed unit sets claim, text and price (grade row of prices.json)
    nm = 'UCC 하와이 코나 커피 337ml 12개입'
    rows = {'B': {'ask': 5800}, 'C': {'ask': 5473}, 'u-X': {'ask': 5800, 'grade': 'B'}}
    setup(run, store, [mk('u-X', 'G00c60e91', nm, 'C', None, '식품>음료>커피/차')], {'by_sku': {'G00c60e91': copy.deepcopy(rows)}})
    r, p = say(run, kit, '커피 있어요?', 'g37a', 1)
    assert p and p['item'] == 'G00c60e91' and p['unit'] == 'u-X' and p['claim'] == 'C' and p['price'] == 5473, r
    assert type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', p
    assert 'C등급' in r['reply'] and '5,473' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    setup(run, store, [mk('u-Y', 'G00c60e91', nm, 'B', None, '식품>음료>커피/차')], {'by_sku': {'G00c60e91': copy.deepcopy(rows)}})
    r, p = say(run, kit, '커피 있어요?', 'g37b', 2)
    assert p and p['claim'] == 'B' and p['price'] == 5800 and 'B등급' in r['reply'] and '5,800' in r['reply'], r
    setup(run, store, [mk('u-M', 'Gmal', '국산 막걸리 말통 2L', 'C', None, '식품>음료')], {'by_sku': {'Gmal': {'C': {'ask': 2520}}}})
    r, p = say(run, kit, '말통 있어요?', 'g37c', 3)
    assert p and p['item'] == 'Gmal' and p['claim'] == 'C' and p['price'] == 2520 and type(p['price']) is int, r
    assert '2,520' in r['reply'] and 'C등급' in r['reply'], r
    # no row at or below the grade now: never a higher grade's ask; playbook ladder list x 0.52 for C
    g = run.__globals__
    assert g['grade_row']({'A': {'ask': 3000}, 'B': {'ask': 2700}}, 'C') is None
    assert g['grade_row']({'C': {'ask': 2000}, 'D': {'ask': 1500}}, 'B') is None
    setup(run, store, [mk('u-Z', 'Gmal', '국산 막걸리 말통 2L', 'C', None, '식품>음료')], {'by_sku': {'Gmal': {'A': {'ask': 3000}, 'B': {'ask': 2700}}}})
    r, p = say(run, kit, '말통 있어요?', 'g37d', 4)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and '지금은 없습니다' in r['reply'], r
    # grade dropped A -> C between ranking and signing: claim C, price from the C row
    nm2 = '국산 현미 2kg'
    invA = [mk('u-D', 'Gdrop', nm2, 'A', None, '식품>곡물')]
    invC = [mk('u-D', 'Gdrop', nm2, 'C', None, '식품>곡물')]
    setup(run, store, invA, {'by_sku': {'Gdrop': {'A': {'ask': 7000}, 'C': {'ask': 5000}}}})
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(invC if k.get('max_age') == 5 else invA)
    r, p = say(run, kit, '현미 있어요?', 'g37e', 5)
    assert p and p['item'] == 'Gdrop' and p['unit'] == 'u-D' and p['claim'] == 'C' and p['price'] == 5000, r
    assert type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', p
    assert 'C등급' in r['reply'] and '5,000' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])


def case_v38(run, kit, store):
    g = run.__globals__
    # (a) a cached offer's unit missing from inventory is never signed
    inv = [mk('u-r1', 'Grice', '햅쌀 백미 쌀 4kg', 'C', None, '식품>곡물')]
    pr = {'by_sku': {'Grice': {'A': {'ask': 18300}, 'B': {'ask': 17900}, 'C': {'ask': 12500}}}}
    setup(run, store, inv, pr)
    store['checkouts.json'] = [{'id': 'co-ghost', 'customer': 'A1', 'sku': 'Grice', 'unit': 'u-ghost', 'price': 12500, 'checkout_jwt': 'x.y.z'}]
    store['customers.json'] = {'A1': {'checkout': 'co-ghost', 'sku': 'Grice', 'unit': 'u-ghost'}}
    store['reservations.json'] = {'u-ghost': {'unit': 'u-ghost', 'sku': 'Grice', 'expires_at': NOW2 + 300, 'claimed_from': 'A1', 'jwt': 'x.y.z', 'checkout': 'co-ghost'}}
    r, p = say(run, kit, '쌀 주세요', 'A1', 1)
    assert p and p['unit'] == 'u-r1' and 'u-ghost' not in json.dumps(r.get('data'), ensure_ascii=False), r
    # (b) C ask with only C units: C at 12,500
    setup(run, store, inv + [mk('u-r2', 'Grice', '햅쌀 백미 쌀 4kg', 'C', None, '식품>곡물')], pr)
    r, p = say(run, kit, '쌀 C등급으로', 'B1', 2)
    assert p and p['item'] == 'Grice' and p['claim'] == 'C' and p['price'] == 12500 and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
    check_sig(kit, r['data']['checkout_jwt'])
    # (c) only a C 총각김치: claim C at 6,500
    inv2 = [mk('u-ck', 'Gck', '총각김치 2kg', 'C', 300, '식품>김치')]
    setup(run, store, inv2, {'by_sku': {'Gck': {'A': {'ask': 11165}, 'C': {'ask': 6500}}}})
    r, p = say(run, kit, '총각김치 있어요?', 'C1', 3)
    assert p and p['unit'] == 'u-ck' and p['claim'] == 'C' and p['price'] == 6500 and '11,165' not in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    # (d) acceptance: same jwt, completed
    ra, pa = say(run, kit, '살게요', 'C1', 4)
    assert ra['state'] == 'completed' and ra['data']['checkout_jwt'] == r['data']['checkout_jwt'], ra
    # owner ask_floor is honoured
    setup(run, store, inv2, {'by_sku': {'Gck': {'C': {'ask': 6500}}}})
    store['gateway_state.json'] = {'ask_floor': {'Gck': {'C': 7000}}}
    r, p = say(run, kit, '총각김치 있어요?', 'C2', 5)
    assert p and p['price'] == 7000 and type(p['price']) is int, r
    # (e) 된장: out, no unrelated push
    setup(run, store, inv2, {'by_sku': {'Gck': {'C': {'ask': 6500}}}})
    r, p = say(run, kit, '된장 있어요?', 'E1', 6)
    assert not p and '없습니다' in r['reply'] and '총각김치' not in r['reply'] and '크레딧' not in r['reply'], r
    # (f) inventory read error: no checkout
    g['load_inventory'] = lambda kit, *a, **k: None
    r, p = say(run, kit, '총각김치 있어요?', 'F1', 7)
    assert not p and not (r.get('data') or {}).get('checkout_jwt'), r


def case_v39(run, kit, store):
    g = run.__globals__
    # (1) cached inventory lists u-a, fresh read no longer has it: u-a is never signed
    cached = [mk('u-a', 'Gr', '국산 현미 2kg', 'B', None, '식품>곡물'), mk('u-b', 'Gr', '국산 현미 2kg', 'B', None, '식품>곡물')]
    fresh = [mk('u-b', 'Gr', '국산 현미 2kg', 'B', None, '식품>곡물')]
    setup(run, store, cached, {'by_sku': {'Gr': {'B': {'ask': 9000}, 'C': {'ask': 7000}}}})
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(fresh if k.get('max_age') in (0, 5) else cached)
    for i, c in enumerate(('L1', 'L2')):
        r, p = say(run, kit, '현미 주세요', c, 1 + i)
        assert not p or p['unit'] != 'u-a', r
        if p:
            assert p['unit'] == 'u-b' and p['claim'] == 'B' and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
            check_sig(kit, r['data']['checkout_jwt'])
    assert 'u-a' not in (store.get('reservations.json') or {}), store['reservations.json']
    # (2) grade dropped B -> C between cache and fresh read: claim C at the C price
    cB = [mk('u-d', 'Gd', '국산 현미 2kg', 'B', None, '식품>곡물')]
    cC = [mk('u-d', 'Gd', '국산 현미 2kg', 'C', None, '식품>곡물')]
    setup(run, store, cB, {'by_sku': {'Gd': {'B': {'ask': 9000}, 'C': {'ask': 7000}}}})
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(cC if k.get('max_age') in (0, 5) else cB)
    r, p = say(run, kit, '현미 있어요?', 'L3', 3)
    assert p and p['unit'] == 'u-d' and p['item'] == 'Gd' and p['claim'] == 'C' and p['price'] == 7000, r
    assert type(p['price']) is int and isinstance(p['task'], str) and p['currency'] == 'credits' and r['state'] == 'completed', p
    assert 'C등급' in r['reply'] and '7,000' in r['reply'], r
    check_sig(kit, r['data']['checkout_jwt'])
    rs = store['reservations.json']['u-d']
    assert rs['jwt'] == r['data']['checkout_jwt'] and rs['claimed_from'] == 'L3', rs
    assert 'lk' not in g['_CACHE']


def case_v40(run, kit, store):
    g = run.__globals__
    S = 'G08f8a849'
    inv = [mk('u-c', S, '햅쌀 백미 쌀 4kg', 'C', None, '식품>곡물')]
    # (a) price re-read live: 12958 cached, file now 12500
    setup(run, store, inv, {'by_sku': {S: {'u-c': {'ask': 12958, 'floor': 639, 'grade': 'C'}}}})
    r0, p0 = say(run, kit, '쌀 주세요', 'K', 1)
    assert p0 and p0['price'] == 12958, r0
    g['load_prices']()
    store['prices.json'] = {'by_sku': {S: {'u-c': {'ask': 12500, 'floor': 635, 'grade': 'C'}}}}
    r, p = say(run, kit, '쌀 주세요', 'K', 2)
    assert p and p['price'] == 12500 and '12,500' in r['reply'] and r['data']['checkout_jwt'] != r0['data']['checkout_jwt'], r
    jp = json.loads(b64u(r['data']['checkout_jwt'].split('.')[1]).decode('utf-8'))
    assert jp['price'] == 12500 and jp['item'] == S and type(jp['price']) is int and isinstance(jp['task'], str) and jp['unit'] == 'u-c', jp
    check_sig(kit, r['data']['checkout_jwt'])
    assert store['reservations.json']['u-c']['price'] == 12500
    # (d) acceptance: same jwt, completed
    ra, pa = say(run, kit, '살게요', 'K', 3)
    assert ra['state'] == 'completed' and ra['data']['checkout_jwt'] == r['data']['checkout_jwt'], ra
    pr = {'by_sku': {S: {'u-c': {'ask': 12500, 'floor': 635, 'grade': 'C'}}}}
    # (b) unit absent from the live inventory: no checkout
    setup(run, store, inv, pr)
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy([] if k.get('max_age') in (0, 5) else inv)
    r, p = say(run, kit, '쌀 주세요', 'B', 4)
    assert not p and not (r.get('data') or {}).get('checkout_jwt'), r
    # (c) only unit reserved by another customer
    setup(run, store, inv, pr)
    store['reservations.json'] = {'u-c': {'unit': 'u-c', 'sku': S, 'expires_at': NOW2 + 300, 'claimed_from': 'O', 'checkout': 'co-o', 'jwt': 'x.y.z'}}
    r, p = say(run, kit, '쌀 주세요', 'N', 5)
    assert not p and '지금은 없습니다' in r['reply'] and '결제' not in r['reply'], r
    # no price row: never signed
    setup(run, store, inv, {'by_sku': {}})
    r, p = say(run, kit, '쌀 주세요', 'N2', 6)
    assert not p and not (r.get('data') or {}).get('checkout_jwt'), r
    assert 'lk' not in g['_CACHE']


def case_v41(run, kit, store):
    g = run.__globals__
    S = 'G08f8a849'
    # grade-exact: C row 12958 never used for a B unit; owner floor B 17900
    inv = [mk('u-b', S, '햅쌀 백미 쌀 4kg', 'B', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {S: {'C': {'ask': 12958}}}})
    store['gateway_state.json'] = {'ask_floor': {S: {'A': 18300, 'B': 17900, 'C': 12500}}}
    r, p = say(run, kit, '쌀 있어요?', 'R1', 1)
    assert p and p['item'] == S and p['unit'] == 'u-b' and p['claim'] == 'B' and p['price'] == 17900, r
    assert type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', p
    check_sig(kit, r['data']['checkout_jwt'])
    # two customers, one unit: never the same unit
    r2, p2 = say(run, kit, '쌀 주세요', 'R2', 2)
    assert not p2 or p2['unit'] != 'u-b', r2
    if not p2:
        assert '지금은 없습니다' in r2['reply'], r2
    # 700 s old hold is released even with a long expires_at
    store['reservations.json'] = {'u-b': {'unit': 'u-b', 'sku': S, 'reserved_at': NOW2 - 700, 'expires_at': NOW2 + 300, 'claimed_from': 'O', 'checkout': 'co-o'}}
    r3, p3 = say(run, kit, '쌀 주세요', 'R3', 3)
    assert p3 and p3['unit'] == 'u-b' and store['reservations.json']['u-b']['claimed_from'] == 'R3', r3
    assert store['reservations.json']['u-b']['reserved_at'] == int(NOW2)
    # kalguksu with only an expired hold is offered
    inv2 = [mk('u-kn', 'Gknd', '군산 엄마손 칼국수 3인세트', 'B', 500, '식품>면')]
    setup(run, store, inv2, {'by_sku': {'Gknd': {'ask': 6200}}})
    store['reservations.json'] = {'u-kn': {'unit': 'u-kn', 'sku': 'Gknd', 'expires_at': NOW2 - 5, 'claimed_from': 'O', 'checkout': 'co-k'}}
    r4, p4 = say(run, kit, '칼국수 있어요?', 'R4', 4)
    assert p4 and p4['unit'] == 'u-kn' and p4['price'] == 6200 and '없습니다' not in r4['reply'], r4
    check_sig(kit, r4['data']['checkout_jwt'])
    assert 'lk' not in g['_CACHE']


def case_v42(run, kit, store):
    # [no hard-coded SKUs]: no catalog SKU id in logic.py; grade B 김치 preferred over C by name match only
    import inspect, re
    g = run.__globals__
    mod = inspect.getmodule(run)
    src = inspect.getsource(mod) if mod else ''
    assert 'OWNER_ASKS' not in g
    assert 'G08f8a849' not in src and 'RICE_SKU' not in g and 'OVERRIDE' not in g and 'BLOCK' not in g
    assert not re.search(r"['\"]G[0-9a-f]{8}['\"]", src), 'fixed SKU in logic'
    nm = '국산100% 전라도 포기김치 김장 배추김치'
    inv = [mk('u-kc', 'Gkc000001', nm, 'C', 300, '식품>김치'), mk('u-kb', 'Gkb000002', nm, 'B', 200, '식품>김치')]
    setup(run, store, inv, {'by_sku': {'Gkc000001': {'ask': 6000}, 'Gkb000002': {'ask': 8200}}})
    assert g['owner_floor']('G08f8a849', 'B') is None
    r, p = say(run, kit, '김치 주세요', 'K42', 1)
    assert p and p['item'] == 'Gkb000002' and p['unit'] == 'u-kb' and p['claim'] == 'B' and p['price'] == 8200, r
    assert type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', p
    check_sig(kit, r['data']['checkout_jwt'])
    assert 'lk' not in g['_CACHE']


def case_v43(run, kit, store):
    g = run.__globals__
    R = 'Grc43'
    rice = '햅쌀 백미 쌀 4kg'
    pr = {'by_sku': {R: {'A': {'ask': 18300}, 'B': {'ask': 17900}, 'C': {'ask': 12500}}, 'Gst43': {'ask': 3000}}}
    # rice held by another customer, starch free: no substitute
    inv = [mk('u-r1', R, rice, 'B', None, '식품>곡물'), mk('u-st', 'Gst43', '감자 전분 1kg', 'A', None, '식품>곡물')]
    setup(run, store, inv, pr)
    store['reservations.json'] = {'u-r1': {'unit': 'u-r1', 'sku': R, 'reserved_at': int(NOW2), 'expires_at': NOW2 + 300, 'claimed_from': 'O', 'checkout': 'co-o'}}
    r, p = say(run, kit, '쌀 있어요?', 'V1', 1)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and '전분' not in r['reply'] and '없습니다' in r['reply'] and r['state'] == 'completed', r
    # min grade B, only C rice: no checkout
    setup(run, store, [mk('u-c', R, rice, 'C', None, '식품>곡물')], pr)
    r, p = say(run, kit, '쌀 B등급 이상으로 주세요', 'V2', 2)
    assert not p and not (r.get('data') or {}).get('checkout_jwt') and r['state'] == 'completed', r
    # quoted unit leaves inventory before acceptance
    inv3 = [mk('u-a', R, rice, 'B', None, '식품>곡물'), mk('u-b', R, rice, 'B', None, '식품>곡물')]
    setup(run, store, inv3, pr)
    r, p = say(run, kit, '쌀 주세요', 'V3', 3)
    assert p, r
    left = [u for u in inv3 if u['unit'] != p['unit']]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(left)
    r2, p2 = say(run, kit, '살게요', 'V3', 4)
    assert (p2 and p2['unit'] != p['unit']) or (not p2 and '없습니다' in r2['reply']), r2
    if p2:
        assert p2['item'] == R and type(p2['price']) is int and r2['state'] == 'completed', r2
        check_sig(kit, r2['data']['checkout_jwt'])
    # never-stocked words
    setup(run, store, inv3, pr)
    for i, t in enumerate(['세제 있어요?', '티슈 있어요?']):
        r, p = say(run, kit, t, 'V4%d' % i, 5 + i)
        assert not p and not (r.get('data') or {}).get('checkout_jwt') and '지금은 없습니다' in r['reply'], r
    # B rice free: one checkout at 17,900
    setup(run, store, [mk('u-g', R, rice, 'B', None, '식품>곡물')], pr)
    r, p = say(run, kit, '쌀 있어요?', 'V5', 7)
    assert p and p['item'] == R and p['unit'] == 'u-g' and type(p['price']) is int and p['price'] == 17900, r
    assert isinstance(p['task'], str) and r['state'] == 'completed', r
    check_sig(kit, r['data']['checkout_jwt'])
    assert 'lk' not in g['_CACHE']


def case_v44(run, kit, store):
    import threading
    g = run.__globals__
    assert g['RES_SECONDS'] == 600
    inv = [mk('u-t1', 'Gt44', '국산 현미 2kg', 'B', None, '식품>곡물')]
    pr = {'by_sku': {'Gt44': {'ask': 9000}}}
    setup(run, store, inv, pr)
    out = {}

    def go(c, n):
        out[c] = say(run, kit, '현미 주세요', c, n)
    ts = [threading.Thread(target=go, args=(c, 400 + i)) for i, c in enumerate(('T1', 'T2'))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(20)
    assert set(out) == {'T1', 'T2'}, out
    wins = [c for c in out if out[c][1]]
    assert len(wins) == 1, out
    w = wins[0]
    lose = [c for c in out if c != w][0]
    rl = out[lose][0]
    assert '지금은 없습니다' in rl['reply'] and '보류' not in rl['reply'] and rl['state'] == 'completed', rl
    rw, pw = out[w]
    assert pw['unit'] == 'u-t1' and pw['item'] == 'Gt44' and type(pw['price']) is int and isinstance(pw['task'], str), pw
    check_sig(kit, rw['data']['checkout_jwt'])
    h = store['reservations.json']['u-t1']
    assert h['expires_at'] == int(NOW2) + 600 and h['claimed_from'] == w, h
    ra, pa = say(run, kit, '살게요', w, 410)
    assert ra['state'] == 'completed' and ra['data']['checkout_jwt'] == rw['data']['checkout_jwt'], ra
    # a unit in reservations/offers_log but not in inventory is never signed
    setup(run, store, inv, pr)
    store['reservations.json'] = {'u-ghost': {'unit': 'u-ghost', 'sku': 'Gt44', 'expires_at': NOW2 + 200, 'claimed_from': 'G1', 'checkout': 'co-gh', 'jwt': 'x.y.z'}}
    store['offers_log.json'] = [{'ts': int(NOW2), 'customer': 'G1', 'result': 'offer', 'detail': {'payload': {'unit': 'u-ghost', 'item': 'Gt44'}}}]
    store['checkouts.json'] = [{'id': 'co-gh', 'customer': 'G1', 'sku': 'Gt44', 'unit': 'u-ghost', 'price': 9000, 'checkout_jwt': 'x.y.z'}]
    store['customers.json'] = {'G1': {'checkout': 'co-gh', 'sku': 'Gt44', 'unit': 'u-ghost'}}
    for i, c in enumerate(('G1', 'G2')):
        r, p = say(run, kit, '현미 주세요', c, 420 + i)
        assert not p or p['unit'] == 'u-t1', r
        assert 'u-ghost' not in json.dumps(r.get('data'), ensure_ascii=False), r
    assert 'lk' not in g['_CACHE']


def case_v45(run, kit, store):
    g = run.__globals__
    R = 'G08f8a849'
    nm = '햅쌀 백미 쌀 4kg'
    pr = {'by_sku': {R: {'A': {'ask': 17696}, 'B': {'ask': 17000}, 'C': {'ask': 12000}}}}
    inv = [mk('u-' + x, R, nm, x, None, '식품>곡물') for x in ('A', 'B', 'C')]
    setup(run, store, inv, pr)
    assert 'gateway_state.json' not in store
    store['owner_asks.json'] = {R: {'A': 18300, 'B': 17900, 'C': 12500}}
    got, keep = {}, {}
    for i, gr in enumerate(('A', 'B', 'C')):
        r, p = say(run, kit, '쌀 %s등급 주세요' % gr, 'Q' + gr, 1 + i)
        assert p and p['item'] == R and p['claim'] == gr and p['unit'] == 'u-' + gr and type(p['price']) is int and isinstance(p['task'], str) and r['state'] == 'completed', r
        check_sig(kit, r['data']['checkout_jwt'])
        got[gr] = p['price']
        keep[gr] = (r, p)
    assert got == {'A': 18300, 'B': 17900, 'C': 12500}, got
    r1, p1 = say(run, kit, '깎아주세요', 'QA', 10)
    assert p1 and p1['id'] == keep['A'][1]['id'] and p1['price'] == 18300 and r1['state'] == 'completed', r1
    assert r1['data']['checkout_jwt'] == keep['A'][0]['data']['checkout_jwt'], r1
    u, hm = g['unit_price'](R, 'u-C', 'C'), None
    assert u[0] == 12500 and u[2] == 10625, u
    setup(run, store, [inv[2]], pr)
    store['owner_asks.json'] = {R: {'A': 18300, 'B': 17900, 'C': 12500}}
    r, p = say(run, kit, '쌀 B등급 주세요', 'QD', 20)
    rp = r['reply']
    assert p and p['claim'] == 'C' and p['price'] == 12500 and p['unit'] == 'u-C', r
    assert 'B는 지금은 없습니다' in rp and rp.index('B는 지금은 없습니다') < rp.index('C등급'), rp
    check_sig(kit, r['data']['checkout_jwt'])
    assert 'lk' not in g['_CACHE']


def case_v46(run, kit, store):
    g = run.__globals__
    R = 'Gown46'
    nm = '햅쌀 백미 쌀 4kg'
    inv = [mk('u-b', R, nm, 'B', None, '식품>곡물'), mk('u-c', R, nm, 'C', None, '식품>곡물')]
    setup(run, store, inv, {'by_sku': {}})
    # owner_asks.json entry with no prices.json row; haggle_min default 85%, clamped
    store['owner_asks.json'] = {R: {'A': 18300, 'B': 17900, 'C': 12500}}
    assert g['unit_price'](R, 'u-b', 'B') == (17900, 17900, 17900)
    assert g['unit_price'](R, 'u-c', 'C')[2] == 10625
    store['owner_asks.json'] = {R: {'B': 17900, 'C': {'ask': 12500, 'haggle_min': 13000}}}
    assert g['unit_price'](R, 'u-c', 'C')[2] == 12500
    store['owner_asks.json'] = {R: {'B': 17900, 'C': {'ask': 12500, 'haggle_min': 100}}}
    assert g['unit_price'](R, 'u-c', 'C')[2] == 635
    store['gateway_state.json'] = {'ask_floor': {R: {'C': 11000}}}
    assert g['unit_price'](R, 'u-c', 'C')[2] == 11000
    store.pop('gateway_state.json')
    store['owner_asks.json'] = {R: {'B': 17900, 'C': {'ask': 12500, 'haggle_min': 10700}}}
    S = {'kit': kit, 'now': NOW2, 'cust': 'P1', 'ctx': 'p1', 'cos': [], 'custs': {}, 'prev': None, 'sold': set()}
    # text cannot move B below the owner ask
    r = g['offer'](S, copy.deepcopy(inv[0]), 1, 17900, 1, 3, '', (17900, 17900, 17900))
    p = r['data']['checkout']
    assert p['price'] == 17900 and type(p['price']) is int and p['item'] == R and p['unit'] == 'u-b' and p['claim'] == 'B', r
    assert isinstance(p['task'], str) and p['currency'] == 'credits' and p['iat'] == int(NOW2), p
    check_sig(kit, r['data']['checkout_jwt'])
    h = store['reservations.json']['u-b']
    assert h['claimed_from'] == 'P1' and h['expires_at'] == int(NOW2) + 600 and h['jwt'] == r['data']['checkout_jwt'], h
    # another customer never gets the held unit
    S2 = dict(S, cust='P2', ctx='p2', cos=[], custs={})
    r2 = g['offer'](S2, copy.deepcopy(inv[0]), 17900, 17900, 1, 0, '', (17900, 17900, 17900))
    p2 = r2['data']['checkout']
    assert p2['unit'] == 'u-c' and p2['price'] == 12500 and p2['claim'] == 'C', r2
    check_sig(kit, r2['data']['checkout_jwt'])
    # haggle on C stops at the owner haggle_min
    r3 = g['offer'](S2, copy.deepcopy(inv[1]), 1, 12500, 1, 3, '', (12500, 10700, 10700))
    assert r3['data']['checkout']['price'] == 10700 and r3['data']['checkout']['unit'] == 'u-c', r3
    S3 = dict(S, cust='P3', ctx='p3', cos=[], custs={})
    r4 = g['offer'](S3, copy.deepcopy(inv[0]), 17900, 17900, 1, 0, '', (17900, 17900, 17900))
    assert not (r4.get('data') or {}).get('checkout_jwt') and '지금은 없습니다' in r4['reply'], r4
    # fresh inventory re-read before signing: unit gone, nothing signed
    store['reservations.json'] = {}
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy([] if k.get('max_age') == 5 else inv)
    r5 = g['offer'](dict(S, cust='P4', ctx='p4', cos=[], custs={}), copy.deepcopy(inv[0]), 17900, 17900, 1, 0, '', (17900, 17900, 17900))
    assert not (r5.get('data') or {}).get('checkout_jwt'), r5
    assert store['reservations.json'] == {}
    assert 'lk' not in g['_CACHE']
