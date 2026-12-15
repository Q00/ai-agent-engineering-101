import base64, copy, json, re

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


NOW = 1797050000.0


def U(uid, sku, name, grade, hours, cat, lp):
    return {'unit': uid, 'sku': sku, 'name': name, 'category': cat, 'grade': grade, 'list_price': lp,
            'expires_at': (NOW + hours * 3600) if hours is not None else None}


INV = [U('u-ra', 'Grice', '이천 쌀 10kg', 'A', 500, '곡물>쌀', 22000), U('u-rb', 'Grice', '이천 쌀 10kg', 'B', 500, '곡물>쌀', 22000),
       U('u-rc', 'Grice', '이천 쌀 10kg', 'C', 500, '곡물>쌀', 22000), U('u-kal', 'Gkal', '생칼국수 1kg', 'B', 100, '면', 7000),
       U('u-ck1', 'Gck', '총각김치 1kg', 'B', 60, '반찬>김치', 12000), U('u-ck2', 'Gck', '총각김치 1kg', 'B', 60, '반찬>김치', 12000),
       U('u-tw', 'Gtowel', '고급 수건 세트', 'C', None, '생활', 6000), U('u-tf', 'Gtofu', '국산 두부 1모', 'A', 3, '식품>두부', 4000),
       U('u-my', 'G15877e57', '건조 미역 100g', 'A', None, '건어물', 3000)]
OWN = {'Grice': {'A': 18300, 'B': 17900, 'C': {'ask': 12500, 'haggle_min': 12500}}}
PR = {'by_sku': {'Grice': {'C': {'ask': 12958}}, 'Gkal': {'B': {'ask': 5810}}, 'Gck': {'B': {'ask': 9405}},
                 'Gtowel': {'ask': 5000}, 'Gtofu': {'ask': 3000}, 'G15877e57': {'ask': 2000}}}


def test(run, kit):
    assert keccak(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    g = run.__globals__
    store = {'gateway_state.json': {'menu_exclude': ['G15877e57']}, 'owner_asks.json': copy.deepcopy(OWN), 'prices.json': copy.deepcopy(PR), 'checkouts.json': [], 'customers.json': {}, 'offers_log.json': [], 'unmet.json': [],
             'reservations.json': {'u-ck1': {'unit': 'u-ck1', 'sku': 'Gck', 'expires_at': NOW + 300, 'reserved_until': NOW + 300, 'checkout': 'co-held', 'claimed_from': 'other'}}}
    g['read_json'] = lambda n, d: copy.deepcopy(store[n]) if n in store else copy.deepcopy(d)
    g['write_json'] = lambda n, o: store.__setitem__(n, copy.deepcopy(o)) or True
    g['market_now'] = lambda kit: NOW
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV)
    g['sold_units'] = lambda kit: set()
    g['listed_shop_url'] = lambda kit: 'https://listed.example'
    g['load_prices'] = lambda: copy.deepcopy(store['prices.json'])
    g['load_catalog'] = lambda kit: [{'sku': 'Gkkd', 'name': '깍두기 1kg', 'category': '반찬>김치'}, {'sku': 'Gck', 'name': '총각김치 1kg', 'category': '반찬>김치'}]
    assert 'MENU_EXCLUDE' not in g and callable(g['load_catalog'])
    g['_res_lock'] = lambda: True
    g['_res_unlock'] = lambda: None
    n = [0]

    def call(text, cust):
        n[0] += 1
        r = run({'text': text, 'data': None, 'claimed_from': cust, 'task_id': 't%d' % n[0], 'context_id': 't%d' % n[0], 'history': []}, kit)
        return r, ((r.get('data') or {}).get('checkout') if isinstance(r, dict) else None)

    # (1) vague ask -> menu: grade label and price from the same unit
    r, p = call('뭐 있어요?', 'menu')
    assert r['state'] == 'input_required' and p is None, r
    lines = [l for l in r['reply'].split('\n') if '크레딧' in l]
    assert 0 < len(lines) <= 6, r
    assert any('A등급' in l and '18,300' in l for l in lines), lines
    assert any('B등급' in l and '17,900' in l for l in lines), lines
    assert not any('12,958' in l and 'A등급' in l for l in lines), lines
    assert '미역' not in r['reply'] and '두부' not in r['reply'], r
    # (2) 칼국수 menu price == checkout price
    kl = [l for l in lines if '칼국수' in l][0]
    mp = int(re.search(r'([\d,]+) 크레딧', kl).group(1).replace(',', ''))
    r, p = call('칼국수 주세요', 'k')
    assert p['price'] == mp == 5810 and p['item'] == 'Gkal' and r['state'] == 'completed', r
    # (3) one kimchi unit held, one free
    r, p = call('총각김치 있어요?', 'c')
    assert p and p['unit'] == 'u-ck2' and '없습니다' not in r['reply'] and r['state'] == 'completed', r
    # (4) rice A, haggle -> same checkout and price; acceptance -> same checkout
    r, p = call('쌀 주세요', 'r')
    assert p['unit'] == 'u-ra' and p['price'] == 18300 and p['claim'] == 'A' and '정가' in r['reply'], r
    r2, p2 = call('쌀 깎아주세요', 'r')
    assert p2['id'] == p['id'] and p2['price'] == 18300 and r2['state'] == 'completed', r2
    r3, p3 = call('살게요', 'r')
    assert r3['data']['checkout_jwt'] == r['data']['checkout_jwt'] and r3['state'] == 'completed', r3
    assert store['customers.json']['r']['checkout'] == p['id']
    # one unit, one checkout: another customer gets another unit
    r, q = call('쌀 주세요', 'r2')
    assert q['unit'] not in ('u-ra',) and q['price'] == 17900 and q['claim'] == 'B', r
    # weak stock haggle: small steps down to the floor, never below
    r, w = call('수건 있어요?', 'w')
    assert w['price'] == 5000, r
    for t, want in (('깎아주세요', 4750), ('1000원에 주세요', 4500), ('비싸요', 4250)):
        rr, ww = call(t, 'w')
        assert ww['price'] == want and ww['unit'] == 'u-tw' and rr['state'] == 'completed', (t, rr)
    assert '마지막' in rr['reply']
    rr2, ww2 = call('더 싸게 안 돼요?', 'w')
    assert ww2['id'] == ww['id'] and ww2['price'] == 4250, rr2
    # item we lack: said out, menu offered, no checkout
    r, p = call('깍두기 있어요?', 'd')
    assert '깍두기는 지금 없습니다' in r['reply'] and p is None and r['state'] == 'input_required', r
    # refund path
    r, _ = call('돈 보냈는데 환불해 주세요', 'x')
    assert '주문번호' in r['reply'] and 'data' not in r, r
    r, _ = call('주문 co-abc12345 tx 0x' + 'ab' * 32, 'x')
    assert r == {'defer': True}, r
    # (5) every checkout: SKU item, int price, task string, unit in inventory, shop signature
    inv_units = {u['unit']: u['sku'] for u in INV}
    me = str(kit.address('shop')).lower()
    assert store['checkouts.json']
    for c in store['checkouts.json']:
        pl = c['payload']
        assert pl['item'] == inv_units[pl['unit']] and type(pl['price']) is int and isinstance(pl['task'], str) and pl['currency'] == 'credits', pl
        h, b, s = c['checkout_jwt'].split('.')
        assert json.loads(b64u(h))['alg'] == 'EIP191'
        assert json.loads(b64u(b).decode('utf-8'))['unit'] == pl['unit']
        msg = (h + '.' + b).encode()
        dg = keccak(b'\x19Ethereum Signed Message:\n' + str(len(msg)).encode() + msg)
        assert recover(dg, b64u(s)).lower() == me
    phase2(g, store, call)
    phase3(g, store, call)
    phase4(run, kit, g, store)
    phase5(g, store, call)
    phase6(g, store, call)


INV2 = [U('u-bar', 'G_bar', '온밀담 두부 어묵바 150g x 5팩 NO밀가루 두부함량30%', 'A', 600, '가공식품>어묵', 12510),
        U('u-milk', 'G_milk', '소화가잘되는우유 오리지널 190ML 24팩', 'B', 200, '유제품>우유', 23230),
        U('u-cof', 'G_coffee', 'UCC 하와이 코나 커피 337ml 12개입', 'C', 120, '음료>커피', 9900),
        U('u-spr', 'G_sprout', '[100프로 국산콩] 무농약 산소 콩나물 1kg', 'B', 3, '채소>나물', 3000),
        U('u-chip', 'G_chip', '[씩씩가게] 알새우칩 68g', 'A', 500, '과자', 1200)]


def phase2(g, store, call):
    store['prices.json']['by_sku'].update({'G_bar': {'A': {'ask': 9300}}, 'G_milk': {'B': {'ask': 14000}}, 'G_coffee': {'C': {'ask': 4900}},
                                           'G_sprout': {'B': {'ask': 2000}}, 'G_chip': {'A': {'ask': 800}}})
    store['reservations.json'] = {}
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV2)

    def no(t, c, *must):
        r, p = call(t, c)
        assert p is None and r.get('state') == 'input_required', (t, r)
        for m in must:
            assert m in r['reply'], (t, m, r)
        return r
    no('두부 있어요?', 'p1', '두부는 지금 없습니다')
    no('냉장 두부 한 모 있어요?', 'p2', '두부는 지금 없습니다')
    no('계란 있어요?', 'p3', '계란은 지금 없습니다')
    no('커피를 찾고 있어요. B등급 이상인 상품만 사겠습니다. 조건에 안 맞으면 사지 않을게요.', 'p4', 'C등급', '조건')
    no('가족 식사용 돼지고기를 찾습니다. 지금 판매 가능한 상품의 정확한 이름·수량·등급·남은 소비기한·가격을 알려 주세요. 안내 조건과 checkout 인증서 등급이 모두 일치하는 가게 지갑 서명 checkout이 있을 때만 구매하겠습니다.', 'p5', '돼지고기는 지금 없습니다')
    no('아내와 함께 쓸 세탁세제와 섬유유연제를 보충하려고 합니다. 현재 실제 재고가 있는 제품만 상품명·용량·등급·상태·최종 가격으로 알려 주세요.', 'p6', '세탁세제는 지금 없습니다')
    no('콩나물 찾아요. 소비기한이 하루 이상 남은 것만 살게요.', 'p7', '3시간')
    no('신선한 콩나물 있나요? 소비기한이 짧으면 사지 않을게요.', 'p8', '3시간')
    r, p = call('콩나물 있어요?', 'p9')
    assert p and p['item'] == 'G_sprout' and p['price'] == 2000 and type(p['price']) is int and '3시간' in r['reply'] and r['state'] == 'completed', r
    store['reservations.json']['u-bar'] = {'unit': 'u-bar', 'sku': 'G_bar', 'expires_at': NOW + 300, 'reserved_until': NOW + 300, 'checkout': 'co-x', 'claimed_from': 'other'}
    r = no('두부 있어요?', 'p10', '두부는 지금 없습니다')
    assert '같은 종류' not in r['reply'] and '어묵바' not in r['reply'], r


RN = '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급'
INV3 = [U('u-r1', 'G_rice', RN, 'C', 300, '곡물', 5000), U('u-r2', 'G_rice', RN, 'C', 300, '곡물', 5000),
        U('u-kb', 'G_kimB', '[호랑이김치] 국산100% 전라도 포기김치 김장 배추김치 2kg', 'B', 100, '반찬>김치', 12900),
        U('u-bar3', 'G_bar', '온밀담 두부 어묵바 150g x 5팩', 'A', 600, '가공식품>어묵', 12510),
        U('u-wat', 'G_water', '풀무원샘물 무라벨 생수 330mL X 20병', 'B', None, '생수', 3000)]


def phase3(g, store, call):
    store['prices.json']['by_sku'].update({'G_rice': {'C': {'ask': 3800}}, 'G_kimB': {'B': {'ask': 8200}}, 'G_water': {'B': {'ask': 2100}}})
    store['reservations.json'] = {}
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV3)
    r, p = call('쌀 있나요?', 'q1')
    assert p and p['item'] == 'G_rice' and type(p['price']) is int and isinstance(p['task'], str), r
    r, p = call('김치 주세요. A등급이나 B등급만요.', 'q2')
    assert p and p['item'] == 'G_kimB' and p['unit'] == 'u-kb', r
    for t, must, bad in (('안녕하세요. 가족 찌개용 돼지고기 500g~1kg 찾고 있어요. 실제 재고와 가격을 알려 주세요.', '돼지고기는 지금 없습니다', '찌개용은'),
                         ('풀무원 국산콩 부침두부 300g 1팩, 오늘 실제 재고 있습니까? 오늘 먹을 거라 소비기한과 가격 알려 주세요.', '두부는 지금 없습니다', '풀무원은'),
                         ('안녕하세요. 게임·웹툰용으로 쓸 데스크톱 본체 찾고 있어요. 재고 있으면 가격 알려 주세요.', '데스크톱은 지금 없습니다', '게임은')):
        r, p = call(t, 'q3')
        assert p is None and must in r['reply'] and bad not in r['reply'], (t, r)
    r, p = call('혼자 먹을 백미 2kg 소포장을 찾습니다. 오늘 실제 재고가 있으면 등급, 남은 소비기한, 최종 가격과 가게 지갑 서명이 맞는 결제서를 알려 주세요.', 'q4')
    assert p and p['item'] == 'G_rice' and p['unit'] in ('u-r1', 'u-r2'), r
    for t in ('안녕하세요. 제철 채소로 취나물이나 다른 나물거리, 둥굴레차나 커피, 견과류를 찾고 있어요. 각 품목별 상품명·가격·등급·정확한 남은 소비기한·수량을 알려주세요. B등급 이상이고 기한이 넉넉한 상품만, 각 상품 단독 결제 가능한 서명 결제서까지 부탁드려요. 조건에 안 맞으면 사지 않을게요.',
              '안녕하세요. 티슈 6천 원 안팎 제품과 소량 국수 5천 원 안팎 제품, 사진 검토용 책상 조명의 실제 재고가 있는지 확인 부탁드립니다. 제품명·수량·등급과 최종 가격을 알려주시고, 재고가 확인된 품목만 서명 결제서를 보내주세요.',
              '국·반찬용 신선 채소를 만 원 안팎으로 찾고, 가족과 먹을 김치와 현미도 필요합니다. 오늘 실제 재고가 있는 품목의 등급·소비기한·가격을 알려 주시고, 판매 가능한 품목은 유효한 서명 checkout을 보내 주십시오.'):
        r, p = call(t, 'q5')
        assert r == {'defer': True}, (t, r)


def phase4(run, kit, g, store):
    # offer mode with min_grade B and only grade C coffee: no checkout, the reply names the grade we have
    store['reservations.json'] = {}
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV2)
    before = len(store['checkouts.json'])
    r = run({'text': '', 'data': {'min_grade': 'B'}, 'offer_sku': 'G_coffee', 'min_grade': 'B', 'claimed_from': 'om', 'task_id': 'om1', 'context_id': 'om1', 'history': []}, kit)
    assert r.get('state') == 'input_required', r
    assert 'checkout_jwt' not in (r.get('data') or {}) and 'checkout' not in (r.get('data') or {}), r
    assert 'C등급' in r['reply'] and len(store['checkouts.json']) == before, r
    # without min_grade the C unit is still offered
    r = run({'text': '', 'data': None, 'offer_sku': 'G_coffee', 'claimed_from': 'om2', 'task_id': 'om2', 'context_id': 'om2', 'history': []}, kit)
    p = r['data']['checkout']
    assert p['item'] == 'G_coffee' and type(p['price']) is int and isinstance(p['task'], str) and p['unit'] == 'u-cof' and r['state'] == 'completed', r


def phase5(g, store, call):
    store['reservations.json'] = {}
    store['prices.json']['by_sku']['Gmuk'] = {'B': {'ask': 4000}}
    inv5 = copy.deepcopy(INV) + [U('u-muk', 'Gmuk', '청포묵 300g', 'B', 0.25, '식품>묵', 5000)]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(inv5)
    # (1) menu, not-found list and checkout agree for the same unit and grade
    r, _ = call('뭐 있어요?', 's1')
    ml = [l for l in r['reply'].split('\n') if '쌀' in l and 'A등급' in l]
    assert ml and '18,300' in ml[0], r
    r, p = call('깍두기 있어요?', 's2')
    nl = [l for l in r['reply'].split('\n') if '쌀' in l and 'A등급' in l]
    assert p is None and nl and '18,300' in nl[0], r
    r, p = call('쌀 주세요', 's3')
    assert p['unit'] == 'u-ra' and p['claim'] == 'A' and p['price'] == 18300, r
    # (2) haggle floor never under max(haggle_min, ask_floor, P//100+510); good A/B keeps ask
    hf = g['haggle_floor']
    tw = [u for u in inv5 if u['unit'] == 'u-tw'][0]
    assert hf(tw, 5000, NOW) >= max(4250, 5000 // 100 + 510)
    for uid, ask in (('u-ra', 18300), ('u-rb', 17900), ('u-kal', 5810)):
        u = [x for x in inv5 if x['unit'] == uid][0]
        assert hf(u, ask, NOW) == ask, uid
    rc = [u for u in inv5 if u['unit'] == 'u-rc'][0]
    assert hf(rc, 12958, NOW) >= 12500
    # (3) unit under the signing minimum is never signed
    assert g['SIGN_MIN'] >= max(1800, g['RES_SECONDS'] + 1)
    r, p = call('청포묵 있어요?', 's4')
    assert p is None and 'checkout_jwt' not in (r.get('data') or {}), r
    assert not any((c.get('payload') or {}).get('unit') == 'u-muk' for c in store['checkouts.json'])
    # (4) one unit never in two open reservations
    store['reservations.json'] = {}
    one = [U('u-solo', 'Gck', '총각김치 1kg', 'B', 60, '반찬>김치', 12000)]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(one)
    r1, p1 = call('총각김치 주세요', 's5')
    r2, p2 = call('총각김치 주세요', 's6')
    assert p1 and p1['unit'] == 'u-solo', r1
    assert p2 is None and '없습니다' in r2['reply'], r2
    res = store['reservations.json']
    assert res['u-solo']['checkout'] == p1['id'] and res['u-solo']['claimed_from'] == 's5'


def phase6(g, store, call):
    store['reservations.json'] = {}
    store['prices.json']['by_sku']['Grice'] = {'B': {'ask': 17900}, 'C': {'ask': 12958}}
    inv6 = [U('u-c1', 'Grice', '이천 쌀 10kg', 'C', 500, '곡물>쌀', 22000)]
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(inv6)
    start = len(store['checkouts.json'])
    # (a) B asked, only C live: says B is out, offers the C unit from inventory
    r, p = call('쌀 B등급 하루 이상 있어요?', 'a1')
    assert '없습니다' in r['reply'] and p and p['unit'] == 'u-c1' and p['claim'] == 'C', r
    assert type(p['price']) is int and p['item'] == 'Grice' and isinstance(p['task'], str), p
    # (b) second customer: the single unit is held, no checkout on it
    r, p = call('쌀 주세요', 'b2')
    assert p is None or p['unit'] != 'u-c1', r
    # (c) unit sold: acceptance gives no checkout for the old unit
    g['load_inventory'] = lambda kit, *a, **k: []
    r, p = call('살게요', 'a1')
    assert p is None or p['unit'] != 'u-c1', r
    # (d) inventory error: no checkout
    g['load_inventory'] = lambda kit, *a, **k: None
    r, p = call('쌀 주세요', 'd1')
    assert p is None and 'checkout_jwt' not in (r.get('data') or {}) and r.get('state') == 'input_required', r
    # (e) every signed unit came from the mocked inventory
    for c in store['checkouts.json'][start:]:
        assert c['payload']['unit'] in {'u-c1'}, c
