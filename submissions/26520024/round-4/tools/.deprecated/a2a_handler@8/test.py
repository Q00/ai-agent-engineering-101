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


def test(run, kit):
    assert keccak(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    g = run.__globals__
    NOW = 1795650000.0
    store = {}

    def U(uid, sku, name, grade, hours, cat='채소'):
        return {'unit': uid, 'sku': sku, 'name': name, 'category': cat, 'grade': grade, 'list_price': 4900, 'expires_at': NOW + hours * 3600, 'cert': {'grade': grade, 'unit': uid}}

    INV = [U('u-c1', 'Gchwi', '국산 취나물 300g', 'B', 20), U('u-c2', 'Gchwi', '국산 취나물 300g', 'B', 30), U('u-c3', 'Gchwi', '국산 취나물 300g', 'C', 10),
           U('u-old', 'Gchwi', '국산 취나물 300g', 'A', 0.5), U('u-ng', 'Gchwi', '국산 취나물 300g', None, 40),
           U('u-k1', 'G7debc60c', '꼬불이 콩나물 1kg', 'C', 8), U('u-s1', 'G5a170ced', '숙주나물 콩나물 사촌', 'C', 9),
           U('u-km', 'Ga6acb15a', '전라도 김치', 'C', 30, '반찬')]
    PR = {'by_sku': {'Gchwi': {'ask': 2370, 'floor': 2000}, 'G7debc60c': {'ask': 2800, 'floor': 2400}, 'G5a170ced': {'ask': 1500, 'floor': 1200}}}
    g['read_json'] = lambda n, d: copy.deepcopy(store.get(n, d))
    g['write_json'] = lambda n, o: store.__setitem__(n, copy.deepcopy(o)) or True
    g['market_now'] = lambda kit: NOW
    g['load_inventory'] = lambda kit, *a, **k: copy.deepcopy(INV)
    g['load_catalog'] = lambda kit: {}
    g['listed_shop_url'] = lambda kit: 'https://listed.example'
    g['load_prices'] = lambda: copy.deepcopy(PR)
    cv = g['counter_value']
    assert cv('1kg 500g') is None and cv('취나물 300g') is None
    assert cv('2500에 돼요?') == 2500 and cv('2만원') == 20000

    def call(text, ctx):
        return run({'text': text, 'data': None, 'claimed_from': 'x', 'task_id': ctx, 'context_id': ctx, 'history': []}, kit)

    # 콩나물 maps to G7debc60c, never 숙주
    r = call('콩나물 있어요?', 'k1')
    p = r['data']['checkout']
    assert p['item'] == 'G7debc60c' and p['unit'] == 'u-k1' and p['price'] == 2800, r
    assert r['state'] == 'input_required' and '정가' in r['reply']
    # signature recovers the shop wallet
    h, pl, sg = r['data']['checkout_jwt'].split('.')
    assert json.loads(b64u(h))['alg'] == 'EIP191'
    assert json.loads(b64u(pl.encode() and pl).decode('utf-8'))['unit'] == 'u-k1'
    msg = (h + '.' + pl).encode()
    digest = keccak(b'\x19Ethereum Signed Message:\n' + str(len(msg)).encode() + msg)
    assert recover(digest, b64u(sg)).lower() == str(kit.address('shop')).lower()
    # haggle in the same context re-prices the same unit
    first_id = p['id']
    r2 = call('500', 'k1')
    p2 = r2['data']['checkout']
    assert p2['item'] == 'G7debc60c' and p2['unit'] == 'u-k1', r2
    assert type(p2['price']) is int and 2400 <= p2['price'] < 2800
    res = store['reservations.json']
    assert [k for k, v in res.items() if v.get('context') == 'k1'] == ['u-k1']
    assert res['u-k1']['checkout'] == p2['id'] != first_id
    for _ in range(5):
        r3 = call('300', 'k1')
    assert r3['data']['checkout']['price'] == 2400
    # sizes are not bids; three customers get three different units
    seen = []
    for i, t in enumerate(['취나물 300g 있어요?', '취나물 있어요?', '취나물 주세요']):
        q = call(t, 'c%d' % i)
        pq = q['data']['checkout']
        assert pq['item'] == 'Gchwi' and pq['price'] == 2370 and isinstance(pq['task'], str)
        assert pq['shop_url'] == 'https://listed.example' and pq['currency'] == 'credits'
        assert pq['claim'] == next(u['grade'] for u in INV if u['unit'] == pq['unit'])
        seen.append(pq['unit'])
    assert len(set(seen)) == 3 and 'u-old' not in seen and 'u-ng' not in seen, seen
    q = call('취나물 있어요?', 'c9')
    if 'data' in q:
        assert q['data']['checkout']['unit'] not in ('u-old', 'u-ng') + tuple(seen)
    # 김치: override not stocked, unpriced same-category item is not quoted; unmet logged
    k = call('김치 있어요?', 'z1')
    assert 'data' not in k and k.get('reply'), k
    assert store['unmet.json'].get('G02f9f99c') == 1
    # refund path
    d = call('결제했는데 정산이 안 됐어요. 주문 co-abc12345 tx 0x' + 'ab' * 32, 'r1')
    assert d == {'defer': True}, d
    d2 = call('돈 보냈는데 환불해 주세요', 'r2')
    assert '주문번호' in d2['reply'] and 'data' not in d2
