import json, re, uuid, base64, math, email.utils, datetime
import httpx

WIN = 600
STEP_PCT = 3
OVERRIDE = {'콩나물': 'G7debc60c', '김치': 'G02f9f99c'}
SUFFIX = ['있어요', '있나요', '주세요', '이에요', '예요', '으로', '에서', '이랑', '하고', '은', '는', '이', '가', '을', '를', '도', '요', '랑', '만', '좀', '에']
STOP = {'있어요', '있나요', '있어', '있음', '주세요', '얼마', '얼마예요', '혹시', '사고', '싶어요', '살게요', '팔아요', '파나요', '그럼', '네', '좋아요', '깎아', '깎아주세요', '할인', '원', '크레딧', '에', '개', '하나', '좀', '그거', '이거', '주', '안녕하세요'}
REFUND = re.compile('환불|결제했|결제 했|결제됐|보냈는데|송금했|입금했|정산이 안|정산 안|미정산|돈만|결제가 안|구매가 안|결제 오류|주문번호')
TXRE = re.compile('0x[0-9a-fA-F]{64}')
ORDRE = re.compile('co-[0-9A-Za-z]{4,}')
NUMRE = re.compile('[0-9][0-9,]*')
WORDRE = re.compile('[가-힣A-Za-z]+')
P = 2 ** 256 - 2 ** 32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
M64 = (1 << 64) - 1


def _rol(v, n):
    n %= 64
    return ((v << n) | (v >> (64 - n))) & M64 if n else v


def keccak256(data):
    data = bytearray(data) + bytes([1])
    while len(data) % 136:
        data.append(0)
    data[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(data), 136):
        for i in range(17):
            A[i % 5][i // 5] ^= int.from_bytes(data[off + 8 * i:off + 8 * i + 8], 'little')
        for rc in RC:
            C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
            D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
            A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
            B = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], ROT[x][y])
            A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
            A[0][0] ^= rc
    return b''.join(A[i % 5][i // 5].to_bytes(8, 'little') for i in range(4))


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        l = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else:
        l = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (l * l - a[0] - b[0]) % P
    return (x, (l * (a[0] - x) - a[1]) % P)


def _mul(k, pt):
    r = None
    while k:
        if k & 1:
            r = _add(r, pt)
        pt = _add(pt, pt)
        k >>= 1
    return r


def recover_address(msg, sig):
    h = int.from_bytes(keccak256(bytes([25]) + b'Ethereum Signed Message:' + bytes([10]) + str(len(msg)).encode() + msg), 'big')
    r = int.from_bytes(sig[:32], 'big')
    s = int.from_bytes(sig[32:64], 'big')
    v = sig[64]
    if v >= 27:
        v -= 27
    y = pow((pow(r, 3, P) + 7) % P, (P + 1) // 4, P)
    if y % 2 != v % 2:
        y = P - y
    rinv = pow(r, -1, N)
    Q = _add(_mul(s * rinv % N, (r, y)), _mul((-h * rinv) % N, G))
    return '0x' + keccak256(Q[0].to_bytes(32, 'big') + Q[1].to_bytes(32, 'big'))[-20:].hex()


def b64d(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def decode_jwt(tok):
    h, p, s = tok.split('.')
    return json.loads(b64d(p)), recover_address((h + '.' + p).encode('ascii'), b64d(s))


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def save_json(path, obj):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def load_prices():
    return load_json('prices.json', {})


def load_reservations():
    return load_json('reservations.json', {})


def save_reservations(r):
    return save_json('reservations.json', r)


def load_checkouts():
    return load_json('checkouts.json', [])


def save_checkouts(c):
    return save_json('checkouts.json', c)


def load_unmet():
    return load_json('unmet.json', {})


def save_unmet(u):
    return save_json('unmet.json', u)


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v)
    except Exception:
        return None


def to_ts(v):
    n = num(v)
    if n is not None:
        return n / 1000.0 if n > 1e12 else float(n)
    if isinstance(v, str):
        try:
            d = datetime.datetime.fromisoformat(v.replace('Z', '+00:00'))
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            return d.timestamp()
        except Exception:
            return None
    return None


def _date_now(r):
    try:
        return float(email.utils.parsedate_to_datetime(r.headers.get('date')).timestamp())
    except Exception:
        return None


def fetch_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
    except Exception as e:
        return None, None, 'network: ' + str(e)[:120]
    if r.status_code != 200:
        return None, None, 'inventory status ' + str(r.status_code)
    try:
        body = r.json()
    except Exception:
        return None, None, 'inventory not json'
    now = _date_now(r)
    if now is None and isinstance(body, dict):
        now = to_ts(body.get('now'))
    if now is None:
        return None, None, 'no market time'
    return body, now, None


def units_of(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('units', 'inventory', 'items', 'stock'):
            v = body.get(k)
            if isinstance(v, list):
                return v
    return []


def uid_of(u):
    return u.get('unit') or u.get('id') or u.get('unit_id')


def candidates(units, prices, now):
    book = prices.get('by_sku') if isinstance(prices, dict) else None
    if not isinstance(book, dict):
        book = {}
    out = []
    for u in units:
        if not isinstance(u, dict):
            continue
        sku = u.get('sku') or u.get('item')
        uid = uid_of(u)
        if not sku or not uid:
            continue
        grade = u.get('grade')
        grade = grade.strip().upper() if isinstance(grade, str) else None
        if grade not in ('A', 'B', 'C'):
            continue
        cost = num(u.get('cost'))
        if not cost or cost <= 0:
            continue
        exp = to_ts(u.get('expires_at') if u.get('expires_at') is not None else u.get('expires'))
        hl = None
        if exp is not None:
            hl = (exp - now) / 3600.0
            if hl < 1:
                continue
        sk = book.get(sku)
        e = sk.get(uid) if isinstance(sk, dict) else None
        if not isinstance(e, dict):
            continue
        ask = num(e.get('ask'))
        fl = num(e.get('floor'))
        if not ask or not fl or ask <= 0 or fl <= 0:
            continue
        fl = int(math.ceil(fl))
        ask = max(int(math.ceil(ask)), fl)
        wh = 0
        if grade == 'A':
            w = num(e.get('warranty_hours'))
            if w and 12 <= w <= 24:
                wh = int(w)
        out.append({'sku': str(sku), 'unit': str(uid), 'name': str(u.get('name') or sku), 'category': str(u.get('category') or ''), 'grade': grade, 'list_price': num(u.get('list_price')), 'hours': hl, 'ask': ask, 'floor': fl, 'cert': u.get('cert') if u.get('cert') is not None else u.get('certificate'), 'warranty': wh})
    return out


def words(text):
    out = []
    for w in WORDRE.findall(text or ''):
        if w in STOP:
            continue
        for s in SUFFIX:
            need = 2 if s in ('이', '가') else 1
            if w.endswith(s) and len(w) - len(s) >= need:
                w = w[:-len(s)]
                break
        if w and w not in STOP and w not in out:
            out.append(w)
    return out


def offer_of(text):
    best = None
    for m in NUMRE.finditer(text or ''):
        nxt = text[m.end():].lstrip()[:3]
        if nxt and nxt[0].isalpha() and not (nxt.startswith('원') or nxt.startswith('크레딧')):
            continue
        try:
            v = int(m.group(0).replace(',', ''))
        except Exception:
            continue
        if v >= 100:
            best = v
    return best


def _key(c):
    return (c['hours'] if c['hours'] is not None else 1e9, c['ask'])


def _mine(r, task_id, now):
    return isinstance(r, dict) and r.get('task_id') == task_id and (num(r.get('expires')) or 0) > now


def pick(cands, ws, res, task_id, now):
    def free(c):
        r = res.get(c['unit'])
        return not isinstance(r, dict) or r.get('task_id') == task_id or (num(r.get('expires')) or 0) <= now

    def best(lst):
        f = [c for c in lst if free(c)]
        if not f:
            return None
        own = [c for c in f if _mine(res.get(c['unit']), task_id, now)]
        return sorted(own or f, key=_key)[0]
    for w in ws:
        if w in OVERRIDE:
            b = best([c for c in cands if c['sku'] == OVERRIDE[w]])
            if b:
                return b, False
    matched = [c for c in cands if any(w in c['name'] for w in ws)]
    b = best(matched)
    if b:
        return b, False
    cats = {c['category'] for c in matched if c['category']}
    if not cats:
        cats = {c['category'] for c in cands if c['category'] and any(w in c['category'] for w in ws)}
    skus = {c['sku'] for c in matched}
    b = best([c for c in cands if c['category'] in cats and c['sku'] not in skus]) or best([c for c in cands if c['category'] in cats])
    return (b, True) if b else (None, False)


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'defer': True, 'error': str(e)[:200]}


def _run(args, kit):
    text = str(args.get('text') or '')
    task_id = str(args.get('task_id') or args.get('context_id') or '')
    if REFUND.search(text) or TXRE.search(text):
        if TXRE.search(text) and ORDRE.search(text):
            return {'defer': True}
        return {'reply': '불편을 드려 정말 죄송합니다. 확인할 수 있도록 주문번호(co-로 시작)와 결제 tx hash(0x...)를 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요. 확인되면 주인이 직접 처리해 드립니다.', 'state': 'input_required'}
    ws = words(text)
    offer = offer_of(text)
    body, now, err = fetch_inventory(kit)
    if err:
        return {'defer': True, 'error': err}
    units = units_of(body)
    live = {str(uid_of(u)) for u in units if isinstance(u, dict) and uid_of(u)}
    cands = candidates(units, load_prices(), now)
    res = load_reservations()
    if not isinstance(res, dict):
        res = {}
    res = {u: r for u, r in res.items() if isinstance(r, dict) and u in live and (num(r.get('expires')) or 0) > now}
    mine = [c for c in cands if _mine(res.get(c['unit']), task_id, now)]
    chosen, alt = None, False
    if ws:
        chosen, alt = pick(cands, ws, res, task_id, now)
    elif mine:
        chosen = mine[0]
    else:
        save_reservations(res)
        return {'defer': True}
    if chosen is None:
        un = load_unmet()
        if not isinstance(un, dict):
            un = {}
        for w in ws[:3]:
            un[w] = (num(un.get(w)) or 0) + 1
        save_unmet(un)
        save_reservations(res)
        j = '/'.join(ws)
        return {'reply': '죄송합니다. 찾으시는 ' + j + ' 은(는) 지금 재고가 없습니다. 다른 품목을 말씀해 주시면 바로 찾아 드릴게요.', 'state': 'input_required'}
    ask, fl = chosen['ask'], chosen['floor']
    cur = ask
    prev = res.get(chosen['unit'])
    if _mine(prev, task_id, now) and num(prev.get('price')):
        cur = max(int(prev['price']), fl)
    note = ''
    if offer is None:
        price = cur
    elif offer >= cur:
        price = offer
        note = ' 제안하신 가격으로 드립니다.'
    else:
        step = max(1, int(math.ceil(ask * STEP_PCT / 100.0)))
        price = max(fl, offer, cur - step)
        note = ' 조금 깎아 드렸습니다.' if price < cur else ' 이 가격이 최저가입니다.'
    price = int(max(int(price), fl))
    cid = 'co-' + uuid.uuid4().hex[:16]
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': chosen['sku'], 'price': price, 'task': (task_id or 't') + '-' + uuid.uuid4().hex[:8], 'currency': 'credits', 'iat': int(now), 'unit': chosen['unit'], 'cert': chosen['cert'], 'claim': chosen['grade'], 'warranty_hours': int(chosen['warranty'])}
    jwt = kit.sign_jwt(payload, 'shop')
    res[chosen['unit']] = {'checkout': cid, 'task_id': task_id, 'expires': int(now) + WIN, 'price': price, 'sku': chosen['sku']}
    save_reservations(res)
    co = load_checkouts()
    if not isinstance(co, list):
        co = []
    co.append({'id': cid, 'task_id': task_id, 'sku': chosen['sku'], 'unit': chosen['unit'], 'price': price, 'iat': int(now), 'checkout_jwt': jwt})
    save_checkouts(co[-300:])
    hl = chosen['hours']
    shelf = (', 유통기한 ' + str(int(hl)) + '시간 남음') if hl is not None else ''
    war = (', 보증 ' + str(chosen['warranty']) + '시간') if chosen['warranty'] else ', 보증 없음'
    lp = chosen['list_price']
    pricing = ('정가 ' + str(int(lp)) + ' → ' + str(price) + '크레딧') if lp else (str(price) + '크레딧')
    head = '찾으신 상품은 지금 없어서 같은 종류로 권해 드립니다: ' if alt else ''
    reply = head + chosen['name'][:40] + ' (' + chosen['grade'] + '등급' + shelf + war + ') ' + pricing + '입니다.' + note + ' data의 checkout_jwt로 10분 안에 결제하실 수 있고, 가격 제안도 받습니다.'
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'checkout_id': cid, 'sku': chosen['sku'], 'unit': chosen['unit'], 'price': price, 'currency': 'credits'}, 'state': 'input_required'}
