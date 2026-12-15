import json, os, re, time
P = 'state/refunds.jsonl'
RC = [0x1,0x8082,0x800000000000808A,0x8000000080008000,0x808B,0x80000001,0x8000000080008081,0x8000000000008009,0x8A,0x88,0x80008009,0x8000000A,0x8000808B,0x800000000000008B,0x8000000000008089,0x8000000000008003,0x8000000000008002,0x8000000000000080,0x800A,0x800000008000000A,0x8000000080008081,0x8000000000008080,0x80000001,0x8000000080008008]
R = [[0,36,3,41,18],[1,44,10,45,2],[62,6,43,15,61],[28,55,25,21,56],[27,20,39,8,14]]
M = (1 << 64) - 1

def _rol(v, n):
    return ((v << n) | (v >> (64 - n))) & M if n else v

def _f(A):
    for rc in RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], R[x][y])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & M & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A

def keccak256(data):
    rate = 136
    p = bytearray(data) + b'\x01'
    while len(p) % rate:
        p += b'\x00'
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            A[i % 5][i // 5] ^= int.from_bytes(blk[i * 8:i * 8 + 8], 'little')
        A = _f(A)
    out = b''.join(A[i % 5][i // 5].to_bytes(8, 'little') for i in range(4))
    return out.hex()

def checksum(addr):
    a = addr.lower()[2:]
    h = keccak256(a.encode())
    return '0x' + ''.join(c.upper() if c.isalpha() and int(h[i], 16) >= 8 else c for i, c in enumerate(a))

def _done(ref):
    try:
        for line in open(P, encoding='utf-8'):
            try:
                if json.loads(line).get('ref_tx', '').lower() == ref.lower():
                    return True
            except Exception:
                pass
    except FileNotFoundError:
        pass
    return False

def run(args, kit):
    to = str(args.get('to', '')).strip()
    ref = str(args.get('ref_tx', '')).strip()
    try:
        wei = int(str(args.get('wei', '')).strip())
    except Exception:
        return {'ok': False, 'error': 'bad wei'}
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}', to):
        return {'ok': False, 'error': 'bad to'}
    if not re.fullmatch(r'0x[0-9a-fA-F]{64}', ref):
        return {'ok': False, 'error': 'bad ref_tx'}
    if wei <= 0:
        return {'ok': False, 'error': 'wei must be > 0'}
    if _done(ref):
        return {'ok': False, 'error': 'already refunded', 'ref_tx': ref}
    to = checksum(to)
    tx = kit.pay(to, wei, ref, 'shop')
    rec = {'t': int(time.time()), 'to': to, 'wei': str(wei), 'ref_tx': ref, 'tx': tx}
    if not kit.testing:
        os.makedirs('state', exist_ok=True)
        with open(P, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return {'ok': True, **rec}
