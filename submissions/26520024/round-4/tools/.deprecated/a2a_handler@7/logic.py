import json, re, time, uuid, base64, math, datetime, email.utils
import httpx

TIMEOUT = 6
INV_TTL = 20
SHOP_TTL = 60
HOLD = 600
SKURE = re.compile('^G[0-9a-f]{8}$')
OVERRIDE = {'콩나물': ['G7debc60c'], '생수': ['G81ed2825', 'G09b4f5ce'], '김치': ['G02f9f99c']}
BLOCK = {'콩나물': ['G5a170ced']}
CAT_HINT = {'시금치': '채소', '상추': '채소', '배추': '채소', '양파': '채소', '대파': '채소', '오이': '채소', '감자': '채소', '고사리': '채소', '우유': '유제품', '치즈': '유제품', '주스': '음료', '사이다': '음료', '콜라': '음료', '물': '음료'}
SUFFIX = ['있어요', '있나요', '주세요', '이에요', '예요', '으로', '에서', '이랑', '하고', '은', '는', '이', '가', '을', '를', '도', '요', '랑', '만', '좀', '에']
STOP = {'있어요', '있나요', '있어', '있음', '주세요', '얼마', '얼마예요', '혹시', '사고', '싶어요', '살게요', '팔아요', '파나요', '그럼', '네', '좋아요', '깎아', '깎아주세요', '할인', '원', '크레딧', '에', '개', '하나', '좀', '그거', '이거', '주', '안녕하세요'}
REFUND = re.compile('환불|결제했|결제 했|결제됐|보냈는데|송금했|입금했|정산이 안|정산 안|미정산|돈만|결제가 안|구매가 안|결제 오류|주문번호')
TXRE = re.compile('0x[0-9a-fA-F]{64}')
ORDRE = re.compile('co-[0-9A-Za-z]{4,}')
NUMRE = re.compile('[0-9][0-9,]*')
WORDRE = re.compile('[가-힣A-Za-z]+')
HAGGLE = re.compile('깎|할인|싸게|비싸|에누리|흥정|낮춰')
_C = {}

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


def load_offers():
    return load_json('offers_log.json', [])


def save_offers(o):
    return save_json('offers_log.json', o)


def load_unmet():
    return load_json('unmet.json', {})


def save_unmet(u):
    return save_json('unmet.json', u)


def pick(d, *ks):
    if not isinstance(d, dict):
        return None
    for k in ks:
        v = d.get(k)
        if v is not None and v != '':
            return v
    return None


def num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    try:
        return int(float(str(v).replace(',', '')))
    except Exception:
        return None


def tsec(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v / 1000) if v > 1e12 else int(v)
    s = str(v).strip()
    if re.fullmatch('[0-9]+([.][0-9]+)?', s):
        return tsec(float(s))
    try:
        d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return int(d.timestamp())
    except Exception:
        return None


def hdr_now(r):
    try:
        h = r.headers.get('date') or r.headers.get('Date')
        return int(email.utils.parsedate_to_datetime(h).timestamp()) if h else None
    except Exception:
        return None


def fetch_inventory(kit):
    m = time.monotonic()
    c = _C.get('inv')
    if c and m - c[0] < INV_TTL:
        return c[1], c[2] + int(m - c[0]), None
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=TIMEOUT)
    except Exception as e:
        return None, None, 'inventory: ' + str(e)[:120]
    if r.status_code != 200:
        return None, None, 'inventory status ' + str(r.status_code)
    try:
        body = r.json()
    except Exception:
        return None, None, 'inventory not json'
    now = hdr_now(r)
    if now is None and isinstance(body, dict):
        now = tsec(body.get('now'))
    if now is None:
        return None, None, 'no market time'
    units = body if isinstance(body, list) else (pick(body, 'units', 'inventory', 'items', 'stock') or [])
    if not isinstance(units, list):
        units = []
    _C['inv'] = (m, units, now)
    return units, now, None


def get_shop_url(kit):
    m = time.monotonic()
    c = _C.get('shop')
    if c and m - c[0] < SHOP_TTL:
        return c[1]
    url = None
    try:
        r = httpx.get(kit.market + '/api/shops', timeout=TIMEOUT)
        if r.status_code == 200:
            body = r.json()
            shops = body if isinstance(body, list) else (pick(body, 'shops', 'items', 'data') or [])
            shops = shops if isinstance(shops, list) else []
            try:
                w = str(kit.address('shop')).lower()
            except Exception:
                w = ''
            for s in shops:
                if isinstance(s, dict) and s.get('name') == kit.name:
                    url = pick(s, 'url', 'shop_url', 'card_url', 'endpoint')
                    break
            if not url and w:
                for s in shops:
                    if isinstance(s, dict) and str(pick(s, 'wallet', 'address', 'shop_wallet') or '').lower() == w:
                        url = pick(s, 'url', 'shop_url', 'card_url', 'endpoint')
                        break
    except Exception:
        url = None
    if url:
        _C['shop'] = (m, str(url))
        return str(url)
    return kit.shop_url


def norm(units, now):
    out = []
    for u in units or []:
        if not isinstance(u, dict):
            continue
        sku = str(pick(u, 'sku', 'item', 'sku_id') or '')
        uid = pick(u, 'unit', 'unit_id', 'id')
        if not SKURE.match(sku) or uid is None:
            continue
        cert = u.get('cert')
        cert = cert if isinstance(cert, dict) else None
        grade = pick(u, 'grade') or pick(cert, 'grade')
        grade = str(grade).upper() if grade else ''
        if grade not in ('A', 'B', 'C'):
            continue
        exp = tsec(pick(u, 'expires_at', 'expires', 'expiry'))
        if exp is None:
            exp = tsec(pick(cert, 'expires_at', 'expires'))
        if exp is not None and exp - now < 3600:
            continue
        out.append({'sku': sku, 'unit': uid, 'uk': str(uid), 'name': str(pick(u, 'name', 'title') or sku), 'cat': str(pick(u, 'category', 'cat') or ''), 'grade': grade, 'cert': cert, 'cost': num(pick(u, 'cost', 'unit_cost')), 'list': num(pick(u, 'list_price', 'list')), 'hours': None if exp is None else int((exp - now) // 3600), 'exp': exp})
    out.sort(key=lambda x: (x['exp'] is None, x['exp'] or 0))
    return out


def price_for(prices, sku, uk, cost):
    src = prices.get('by_sku') if isinstance(prices.get('by_sku'), dict) else prices
    e = src.get(sku)
    rec = None
    if isinstance(e, dict):
        if isinstance(e.get(uk), dict):
            rec = e[uk]
        elif isinstance(e.get('units'), dict) and isinstance(e['units'].get(uk), dict):
            rec = e['units'][uk]
        elif 'ask' in e:
            rec = e
    if rec is None:
        return None
    ask = num(rec.get('ask'))
    if ask is None or ask <= 0:
        return None
    floor = num(rec.get('floor'))
    if floor is None or rec.get('cost_estimated'):
        if cost is None:
            return None
        floor = cost + ask // 100 + 210 + math.ceil(cost * 0.15)
    ask = max(ask, floor)
    wh = max(0, min(72, num(rec.get('warranty_hours')) or 0))
    return ask, floor, wh


def words(text):
    out = []
    for w in WORDRE.findall(text or ''):
        if w not in STOP:
            for s in SUFFIX:
                if w.endswith(s) and len(w) > len(s):
                    w = w[:-len(s)]
                    break
        if w in STOP:
            continue
        if len(w) < 2 and w not in OVERRIDE and w not in CAT_HINT:
            continue
        out.append(w)
    return out


def match(ws, stock):
    for w in ws:
        if w in OVERRIDE:
            c = [u for u in stock if u['sku'] in OVERRIDE[w]]
            if c:
                return c, 'exact', w
    for w in ws:
        c = [u for u in stock if w in u['name'] and u['sku'] not in BLOCK.get(w, [])]
        if c:
            return c, 'exact', w
    for w in ws:
        c = [u for u in stock if u['cat'] and w in u['cat']]
        if c:
            return c, 'alt', w
        h = CAT_HINT.get(w)
        if h:
            c = [u for u in stock if h in u['cat']]
            if c:
                return c, 'alt', w
    return [], None, None


def clean(res, now):
    res = res if isinstance(res, dict) else {}
    units = res.get('units') if isinstance(res.get('units'), dict) else {}
    ctx = res.get('ctx') if isinstance(res.get('ctx'), dict) else {}
    units = {k: v for k, v in units.items() if isinstance(v, dict) and (num(v.get('exp')) or 0) > now}
    ctx = {k: v for k, v in ctx.items() if isinstance(v, dict) and (num(v.get('exp')) or 0) > now}
    return {'units': units, 'ctx': ctx}


def free(res, uk, ctx):
    r = res['units'].get(uk)
    return r is None or (bool(ctx) and r.get('ctx') == ctx)


def append_log(load, save, entry, cap):
    try:
        lst = load()
        lst = lst if isinstance(lst, list) else []
        lst.append(entry)
        save(lst[-cap:])
    except Exception:
        pass


def sign(kit, u, price, ask, floor, wh, now, ctx, res, rnd):
    co = 'co-' + uuid.uuid4().hex[:16]
    p = {'id': co, 'shop': kit.name, 'shop_url': get_shop_url(kit), 'item': u['sku'], 'unit': u['unit'], 'price': int(price), 'currency': 'credits', 'task': 'task-' + uuid.uuid4().hex, 'claim': u['grade'], 'warranty_hours': int(wh), 'iat': int(now)}
    if u['cert']:
        p['cert'] = u['cert']
    jwt = kit.sign_jwt(p, 'shop')
    exp = int(now) + HOLD
    old = res['ctx'].get(ctx) if ctx else None
    if old and old.get('unit') != u['uk']:
        res['units'].pop(old.get('unit'), None)
    res['units'][u['uk']] = {'co': co, 'exp': exp, 'ctx': ctx, 'sku': u['sku']}
    if ctx:
        res['ctx'][ctx] = {'unit': u['uk'], 'sku': u['sku'], 'price': int(price), 'ask': int(ask), 'floor': int(floor), 'wh': int(wh), 'round': rnd, 'co': co, 'exp': exp}
    save_reservations(res)
    append_log(load_checkouts, save_checkouts, {'id': co, 'ctx': ctx, 'now': int(now), 'payload': p, 'checkout_jwt': jwt}, 500)
    append_log(load_offers, save_offers, {'id': co, 'now': int(now), 'price': int(price), 'floor': int(floor), 'checkout_jwt': jwt}, 300)
    return p, jwt


def offer_text(u, price, prefix):
    s = prefix + u['name'] + ' (' + u['grade'] + '등급'
    if u['hours'] is not None:
        s += ', 유통기한 ' + str(u['hours']) + '시간 남음'
    s += '): 정가 ' + (format(u['list'], ',') if u['list'] else '-') + ' → ' + format(int(price), ',') + ' 크레딧. 결제용 checkout_jwt를 데이터에 넣어 드렸어요(10분 유효). 가격 제안도 말씀해 주세요.'
    return s


def bid_of(text):
    ns = [num(x) for x in NUMRE.findall(text or '')]
    ns = [n for n in ns if n is not None and n >= 100]
    return max(ns) if ns else None


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'reply': '죄송해요, 잠시 문제가 생겼어요. 조금 뒤 다시 말씀해 주세요.', 'data': {'error': str(e)[:200]}, 'state': 'input_required'}


def _run(args, kit):
    text = str(args.get('text') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    if REFUND.search(text) or TXRE.search(text):
        tx = TXRE.search(text)
        od = ORDRE.search(text)
        if tx and od:
            return {'defer': True}
        need = []
        if not od:
            need.append('주문번호(co-로 시작)')
        if not tx:
            need.append('결제 tx 해시(0x...)')
        return {'reply': '불편을 드려 죄송합니다. 확인 후 규칙대로 처리해 드릴게요. ' + ', '.join(need) + '를 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요.', 'data': {'need': need}, 'state': 'input_required'}
    units, now, err = fetch_inventory(kit)
    if err:
        return {'reply': '지금 재고 확인이 늦어지고 있어요. 잠시 뒤 다시 말씀해 주시면 바로 안내해 드릴게요.', 'data': {'error': err}, 'state': 'input_required'}
    stock = norm(units, now)
    prices = load_prices()
    prices = prices if isinstance(prices, dict) else {}
    res = clean(load_reservations(), now)
    ws = words(text)
    bid = bid_of(text)
    cands, kind, w = match(ws, stock)
    cur = res['ctx'].get(ctx) if ctx else None
    if cur and (not cands or cur.get('sku') in [x['sku'] for x in cands]):
        u = next((x for x in stock if x['uk'] == cur.get('unit')), None)
        ask, floor, prev = num(cur.get('ask')), num(cur.get('floor')), num(cur.get('price'))
        if u and ask and floor and prev:
            wh = num(cur.get('wh')) or 0
            rnd = num(cur.get('round')) or 0
            if bid is not None and bid >= prev:
                price = prev
            elif bid is not None and bid >= math.ceil(floor * 1.03):
                price = bid
            elif bid is not None or HAGGLE.search(text):
                rnd += 1
                price = floor if rnd >= 3 else max(floor, int(prev * (0.95 if rnd == 1 else 0.97)))
            else:
                price = prev
            price = max(int(price), floor)
            p, jwt = sign(kit, u, price, ask, floor, wh, now, ctx, res, rnd)
            pre = ''
            if price < prev:
                pre = '네, 그 값에 맞춰 드릴게요. ' if bid is not None and price == bid else '조금 깎아 드릴게요. '
                if price == floor:
                    pre = '이게 제가 드릴 수 있는 최저가예요. '
            return {'reply': offer_text(u, price, pre), 'data': {'checkout_jwt': jwt, 'checkout': p}, 'state': 'input_required'}
        res['ctx'].pop(ctx, None)
    if not cands:
        if ws:
            un = load_unmet()
            un = un if isinstance(un, dict) else {}
            for x in ws[:3]:
                un[x] = (num(un.get(x)) or 0) + 1
            save_unmet(un)
        names = []
        for u in stock:
            if u['name'] not in names and price_for(prices, u['sku'], u['uk'], u['cost']):
                names.append(u['name'])
            if len(names) >= 5:
                break
        if not names:
            return {'reply': '죄송해요, 지금은 바로 팔 수 있는 재고가 없어요.', 'data': {'available': []}, 'state': 'input_required'}
        return {'reply': '찾으시는 물건은 지금 없어요. 지금 있는 물건: ' + ', '.join(names) + '. 원하시는 걸 말씀해 주세요.', 'data': {'available': names}, 'state': 'input_required'}
    priced = False
    for u in cands:
        pr = price_for(prices, u['sku'], u['uk'], u['cost'])
        if not pr:
            continue
        priced = True
        if not free(res, u['uk'], ctx):
            continue
        ask, floor, wh = pr
        price = ask
        if bid is not None and math.ceil(floor * 1.03) <= bid < ask:
            price = bid
        p, jwt = sign(kit, u, price, ask, floor, wh, now, ctx, res, 0)
        pre = ('찾으신 ' + w + '는 지금 없어서 같은 종류로 권해 드려요: ') if kind == 'alt' else ''
        return {'reply': offer_text(u, price, pre), 'data': {'checkout_jwt': jwt, 'checkout': p}, 'state': 'input_required'}
    if not priced:
        return {'defer': True}
    return {'reply': '말씀하신 ' + w + '는 지금 모두 다른 손님 결제 대기 중이에요. 10분쯤 뒤 다시 물어봐 주세요.', 'data': {'reserved': True}, 'state': 'input_required'}
