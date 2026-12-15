import json, re, uuid, base64, math, os, time, email.utils
import httpx

WIN = 600
OVERRIDE = {'콩나물': 'G7debc60c', '김치': 'G02f9f99c'}
SUFFIX = ['있어요', '있나요', '주세요', '이에요', '예요', '으로', '에서', '이랑', '하고', '은', '는', '이', '가', '을', '를', '도', '요', '랑', '만', '좀']
STOP = {'있어요', '있나요', '있어', '있음', '주세요', '얼마', '얼마예요', '혹시', '사고', '싶어요', '살게요', '팔아요', '파나요', '그럼', '네', '좋아요', '깎아', '깎아주세요', '할인', '원', '크레딧', '에', '개', '하나', '좀', '그거', '이거'}
REFUND = re.compile('환불|결제했|결제 했|결제됐|보냈는데|송금했|입금했|정산이 안|정산 안|미정산|돈만|결제가 안|구매가 안|결제 오류')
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
        return v if v is not None else default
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


def _date_now(r):
    try:
        return float(email.utils.parsedate_to_datetime(r.headers.get('date')).timestamp())
    except Exception:
        return None


def fetch_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
        if r.status_code == 200:
            body = r.json()
            now = _date_now(r)
            if now is None and isinstance(body, dict) and isinstance(body.get('now'), (int, float)):
                now = float(body['now'])
            if now is not None:
                return body, now, 'live'
    except Exception:
        pass
    try:
        age = time.time() - os.path.getmtime('inventory_cache.json')
        c = load_json('inventory_cache.json', None)
        if age < 120 and isinstance(c, dict):
            body = c.get('body', c)
            n0 = c.get('now') or (body.get('now') if isinstance(body, dict) else None)
            if isinstance(n0, (int, float)):
                return body, float(n0) + age, 'cache'
    except Exception:
        pass
    return None, None, 'none'


def units_of(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ('units', 'inventory', 'items', 'stock'):
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict) and isinstance(v.get('units'), list):
                return v['units']
    return []


def _n(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def norm(u, now):
    if not isinstance(u, dict):
        return None
    uid = u.get('unit') or u.get('unit_id') or u.get('id')
    sku = u.get('sku') or u.get('item')
    if not isinstance(uid, str) or not isinstance(sku, str):
        return None
    exp = _n(u.get('expires_at')) or _n(u.get('expires'))
    hl = None
    if exp is not None:
        hl = (exp - now) / 3600.0
    elif _n(u.get('hours_left')) is not None:
        hl = float(u['hours_left'])
    return {'uid': uid, 'sku': sku, 'name': str(u.get('name') or ''), 'cat': str(u.get('category') or ''), 'grade': str(u.get('grade') or ''), 'cost': _n(u.get('cost')), 'list': _n(u.get('list_price')), 'cert': u.get('cert'), 'hl': hl}


def words_of(text):
    out = []
    for w in re.split('[^0-9A-Za-z가-힣]+', text or ''):
        if not w or w in STOP or re.search('[0-9]', w):
            continue
        if w not in out:
            out.append(w)
        for s in SUFFIX:
            if len(w) > len(s) and w.endswith(s):
                w2 = w[:-len(s)]
                if w2 not in STOP and w2 not in out:
                    out.append(w2)
                break
    return [w for w in out if w not in STOP and not re.fullmatch('[A-Za-z]+', w)]


def parse_price(text, data):
    for k in ('price', 'offer', 'counter', 'amount'):
        v = data.get(k)
        if _n(v) is not None and v > 0:
            return int(v)
        if isinstance(v, str) and v.strip().isdigit():
            return int(v.strip())
    tagged = None
    plain = None
    for m in re.finditer('([0-9][0-9,]*) *(원|크레딧|credits|credit|cr|kg|ml|mL|g|L|l|개|구|병|팩|봉|T|인분|%|시간|분)?', text or ''):
        try:
            n = int(m.group(1).replace(',', ''))
        except Exception:
            continue
        u = m.group(2)
        if u in ('원', '크레딧', 'credits', 'credit', 'cr'):
            if tagged is None:
                tagged = n
        elif u is None and n >= 300:
            plain = n
    return tagged if tagged is not None else plain


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception:
        return {'defer': True}


def _run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    key = str(args.get('task_id') or args.get('context_id') or args.get('claimed_from') or 'anon')
    if REFUND.search(text) or data.get('tx_hash') or data.get('order_id'):
        if re.search('0x[0-9a-fA-F]{64}', text) or data.get('tx_hash'):
            return {'defer': True}
        return {'reply': '불편을 드려 정말 죄송합니다. 바로 확인해 드리겠습니다. 주문번호(co-로 시작)와 결제 트랜잭션 해시(0x...)를 보내 주세요. 개인키나 시드 문구는 절대 보내지 마세요.', 'state': 'input_required'}
    words = words_of(text)
    body, now, src = fetch_inventory(kit)
    if body is None or now is None:
        return {'defer': True}
    units = [x for x in (norm(u, now) for u in units_of(body)) if x]
    inst = {u['uid'] for u in units}
    book = load_prices()
    by = book.get('by_sku') if isinstance(book, dict) and isinstance(book.get('by_sku'), dict) else {}
    res = load_json('reservations.json', {})
    if not isinstance(res, dict):
        res = {}
    res = {k: v for k, v in res.items() if isinstance(v, dict) and k in inst and (_n(v.get('expires')) or 0) > now}
    rows = load_json('checkouts.json', [])
    if not isinstance(rows, list):
        rows = []
    rows = [r for r in rows if isinstance(r, dict)]

    def row_exp(r):
        return _n(r.get('expires')) or ((_n(r.get('iat')) or 0) + WIN)

    own = None
    for r in rows:
        if r.get('task_id') == key and row_exp(r) > now and r.get('unit') in inst:
            own = r
    for k, v in res.items():
        if v.get('task') == key and own is None:
            own = {'unit': k, 'sku': next((u['sku'] for u in units if u['uid'] == k), None)}

    def blocked(uid):
        r = res.get(uid)
        if r and r.get('task') != key:
            return True
        for row in rows:
            if row.get('unit') == uid and row.get('task_id') != key and row_exp(row) > now:
                return True
        return False

    def entry(u):
        e = by.get(u['sku'])
        e = e.get(u['uid']) if isinstance(e, dict) else None
        if not isinstance(e, dict) or _n(e.get('ask')) is None or e['ask'] <= 0:
            return None
        a = int(e['ask'])
        f = _n(e.get('floor'))
        if f is None:
            return None
        return a, min(int(math.ceil(f)), a)

    def eligible(u):
        return u['cost'] is not None and u['cost'] > 0 and (u['hl'] is None or u['hl'] >= 1) and entry(u) is not None and not blocked(u['uid'])

    direct = []
    if isinstance(data.get('sku'), str):
        direct.append(data['sku'])
    for w in words:
        for k, v in OVERRIDE.items():
            if k in w and v not in direct:
                direct.append(v)
    score = {}
    for u in units:
        s = sum(2 for w in words if w in u['name']) + sum(1 for w in words if u['cat'] and w in u['cat'])
        if s:
            score[u['sku']] = max(score.get(u['sku'], 0), s)
    direct += [k for k in sorted(score, key=lambda k: -score[k]) if k not in direct]
    if not direct and own and own.get('sku'):
        direct.append(own['sku'])
    if not direct:
        if not words:
            return {'defer': True}
        un = load_json('unmet.json', {})
        if not isinstance(un, dict):
            un = {}
        un[words[0]] = (_n(un.get(words[0])) or 0) + 1
        save_json('unmet.json', un)
        return {'reply': '죄송해요, 찾으시는 ' + words[0] + ' 상품은 지금 없어요. 다른 물건이 필요하시면 말씀해 주세요.', 'state': 'completed'}
    order = []
    for s in direct:
        if s not in order:
            order.append(s)
        cat = next((u['cat'] for u in units if u['sku'] == s and u['cat']), '')
        if cat:
            for u in units:
                if u['cat'] == cat and u['sku'] not in order:
                    order.append(u['sku'])
    pick = None
    for s in order:
        el = [u for u in units if u['sku'] == s and eligible(u)]
        if not el:
            continue
        mine = [u for u in el if own and u['uid'] == own.get('unit')]
        pick = mine[0] if mine else sorted(el, key=lambda u: (u['hl'] is None, u['hl'] or 0))[0]
        break
    if pick is None:
        un = load_json('unmet.json', {})
        if not isinstance(un, dict):
            un = {}
        un[direct[0]] = (_n(un.get(direct[0])) or 0) + 1
        save_json('unmet.json', un)
        return {'reply': '죄송해요, 해당 상품은 지금 남은 것이 모두 다른 손님 결제 대기 중이거나 판매할 수 없는 상태예요. 10분쯤 뒤에 다시 물어봐 주세요.', 'state': 'completed'}
    sku = pick['sku']
    uid = pick['uid']
    ask, floor = entry(pick)
    Pn = parse_price(text, data)
    haggle = bool(re.search('깎|싸게|할인|비싸|에누리', text))
    prev = None
    for r in rows:
        if r.get('task_id') == key and r.get('sku') == sku and isinstance(r.get('price'), int):
            prev = r['price']
    note = ''
    if Pn is not None and Pn >= ask:
        price = ask
    elif Pn is not None and Pn >= math.ceil(floor * 1.03):
        price = Pn
        note = '말씀하신 ' + format(Pn, ',') + '크레딧에 드릴게요. '
    elif Pn is not None or haggle:
        base = prev if prev is not None and prev < ask else ask
        step = 0.95 if base >= ask else 0.97
        price = max(floor, int(math.ceil(base * step)))
        if Pn is not None and Pn >= price:
            price = Pn
        note = ('말씀하신 ' + format(Pn, ',') + '크레딧은 어렵고, ' if Pn is not None else '') + format(price, ',') + '크레딧까지 해 드릴게요' + (' (더는 못 깎아요)' if price <= floor else '') + '. '
    else:
        price = prev if prev is not None and floor <= prev < ask else ask
    price = int(max(floor, min(int(price), ask)))
    cid = 'co-' + uuid.uuid4().hex[:16]
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': price, 'task': 't-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': uid, 'claim': pick['grade'], 'warranty_hours': 0}
    if pick['cert'] is not None:
        payload['cert'] = pick['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    try:
        _, addr = decode_jwt(jwt)
        if addr.lower() != str(kit.address('shop')).lower():
            return {'defer': True}
    except Exception:
        return {'defer': True}
    exp = int(now) + WIN
    res[uid] = {'task': key, 'checkout_id': cid, 'expires': exp}
    rows.append({'id': cid, 'task_id': key, 'context_id': args.get('context_id'), 'sku': sku, 'unit': uid, 'price': price, 'iat': int(now), 'expires': exp, 'checkout_jwt': jwt})
    rows = [r for r in rows if row_exp(r) > now - 3 * 3600][-500:]
    save_json('reservations.json', res)
    save_json('checkouts.json', rows)
    name = pick['name'][:30]
    head = (name + ' 있어요. ') if sku in direct[:1] or sku in score else ('찾으신 상품은 없지만 같은 종류로 ' + name + ' 있어요. ')
    info = (pick['grade'] + '등급' if pick['grade'] else '등급 미표시') + (', 유통기한 약 ' + str(int(pick['hl'])) + '시간 남음' if pick['hl'] is not None else '') + '. '
    lp = int(pick['list']) if pick['list'] is not None else ask
    reply = head + info + note + '정가 ' + format(lp, ',') + ' → ' + format(price, ',') + '크레딧. 결제는 data의 checkout_jwt로 해 주세요 (10분 유효).'
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'checkout_id': cid, 'item': sku, 'unit': uid, 'price': price, 'currency': 'credits', 'expires': exp}, 'state': 'input_required'}
