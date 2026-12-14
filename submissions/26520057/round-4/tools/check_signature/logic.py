import base64, json, time, httpx
P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

def rol(a, n):
    n %= 64
    return ((a >> (64 - n)) | (a << n)) & (2**64 - 1)

def keccak(data):
    d = bytearray(data) + b'\x01'
    d += bytes(-len(d) % 136)
    d[-1] |= 0x80
    l = [[0] * 5 for _ in range(5)]
    for o in range(0, len(d), 136):
        for i in range(17):
            l[i % 5][i // 5] ^= int.from_bytes(d[o + 8 * i:o + 8 * i + 8], 'little')
        R = 1
        for _ in range(24):
            C = [l[x][0] ^ l[x][1] ^ l[x][2] ^ l[x][3] ^ l[x][4] for x in range(5)]
            D = [C[(x + 4) % 5] ^ rol(C[(x + 1) % 5], 1) for x in range(5)]
            l = [[l[x][y] ^ D[x] for y in range(5)] for x in range(5)]
            x, y = 1, 0
            cur = l[x][y]
            for t in range(24):
                x, y = y, (2 * x + 3 * y) % 5
                cur, l[x][y] = l[x][y], rol(cur, (t + 1) * (t + 2) // 2)
            for y in range(5):
                T = [l[x][y] for x in range(5)]
                for x in range(5):
                    l[x][y] = T[x] ^ ((~T[(x + 1) % 5]) & T[(x + 2) % 5])
            for j in range(7):
                R = ((R << 1) ^ ((R >> 7) * 0x71)) % 256
                if R & 2:
                    l[0][0] ^= 1 << ((1 << j) - 1)
    return b''.join(l[i % 5][i // 5].to_bytes(8, 'little') for i in range(4))

def add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0: return None
        m = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P

def mul(k, q):
    r = None
    while k:
        if k & 1: r = add(r, q)
        q = add(q, q)
        k >>= 1
    return r

def addr(q):
    return '0x' + keccak(q[0].to_bytes(32, 'big') + q[1].to_bytes(32, 'big'))[12:].hex()

def digest(msg):
    return int.from_bytes(keccak(b'\x19Ethereum Signed Message:\n' + str(len(msg)).encode() + msg), 'big')

def recover(msg, sig):
    if len(sig) != 65: raise ValueError('signature length %d' % len(sig))
    r, s, v = int.from_bytes(sig[:32], 'big'), int.from_bytes(sig[32:64], 'big'), sig[64]
    v = v - 27 if v >= 27 else v
    if v not in (0, 1) or not 0 < r < N or not 0 < s < N: raise ValueError('bad r/s/v')
    y2 = (pow(r, 3, P) + 7) % P
    y = pow(y2, (P + 1) // 4, P)
    if y * y % P != y2: raise ValueError('r is not on the curve')
    if y % 2 != v: y = P - y
    ri = pow(r, -1, N)
    return addr(add(mul(s * ri % N, (r, y)), mul(-digest(msg) * ri % N, G)))

def unb64(x):
    return base64.urlsafe_b64decode(x + '=' * (-len(x) % 4))

def selftest():
    ok = keccak(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    one = '0x7e5f4552091a69125d5dfcb7b8c2659029395bdf'
    ok = ok and addr(G) == one
    msg = b'a.b' * 100
    R = mul(2, G)
    s = pow(2, -1, N) * (digest(msg) + R[0]) % N
    sig = R[0].to_bytes(32, 'big') + s.to_bytes(32, 'big') + bytes([27 + R[1] % 2])
    return bool(ok and recover(msg, sig) == one and recover(msg + b'x', sig) != one)

def run(args, kit):
    st = selftest()
    if args.get('selftest') or not st:
        return {'selftest': st}
    me = kit.address('shop')
    out = {'selftest': st, 'wallet': me, 'shop_url': kit.shop_url, 'checks': []}
    for i in range(5):
        k = 'selftest-%d-%d' % (i, int(time.time() * 1000))
        j = kit.sign_jwt({'id': k, 'shop': 'cheapest-in-town', 'shop_url': kit.shop_url, 'item': 'selftest', 'price': 1, 'task': k, 'currency': 'credits', 'iat': int(time.time()), 'unit': 'selftest', 'claim': 'C', 'warranty_hours': 24}, 'shop')
        try:
            h, p, s = j.split('.')
            sig = unb64(s)
            a = recover((h + '.' + p).encode(), sig)
            out['checks'].append({'match': a.lower() == me.lower(), 'recovered': a, 'v': sig[64], 'header': unb64(h).decode(), 'canon_payload': unb64(p) == kit.canon(json.loads(unb64(p))), 'length': len(j)})
        except Exception as e:
            out['checks'].append({'error': repr(e)[:200]})
    joins, after, done, err = [], 0, False, None
    try:
        t0 = time.time()
        while time.time() - t0 < 120:
            x = httpx.get(kit.market + '/api/ledger', params={'after': after}, timeout=15).json()
            for e in x:
                d = e.get('data') or {}
                if e.get('kind') == 'join' and d.get('name') == 'cheapest-in-town':
                    joins.append({'seq': e['seq'], 'ts': e['ts'], 'role': d.get('role'), 'url': d.get('url'), 'pubkey': d.get('pubkey')})
            if not x:
                done = True
                break
            after = x[-1]['seq']
    except Exception as e:
        err = repr(e)[:200]
    out.update({'joins': joins[-8:], 'join_count': len(joins), 'last_seq': after, 'ledger_done': done, 'ledger_error': err})
    if joins:
        out['registered_wallet_match'] = str(joins[-1]['pubkey']).lower() == me.lower()
        out['registered_url_match'] = str(joins[-1]['url']).rstrip('/') == str(kit.shop_url).rstrip('/')
    return out
