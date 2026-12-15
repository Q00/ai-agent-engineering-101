import json, re, uuid, math, os, time, email.utils
import httpx

RES = 'reservations.json'
CO = 'checkouts.json'
UNMET = 'unmet.json'
HOLD = 300
CO_WINDOW = 600
SKU_RE = re.compile(r'G[0-9a-f]{8}')
HASH_RE = re.compile(r'0x[0-9a-fA-F]{8,}')
HAGGLE = ('깎', '할인', '싸게', '에누리', '비싸', '네고', '디씨')
REFUND = ('환불', '결제했', '송금했', '정산', '안 됐', '안됐', '오류', '돈만', '못 받', '못받', '미정산', '결제가 안', '보냈는데')
STOP = {'있어요', '있나요', '있습니까', '있어', '있음', '주세요', '얼마', '얼마에요', '얼마예요', '사고', '싶어요', '파나요', '팔아요', '혹시', '그거', '말고', '다른', '거', '것', '좀', '네', '안녕하세요', '구해요', '찾아요', '찾는데요', '원', '크레딧'}
PART = ('이에요', '예요', '이요', '은', '는', '이', '가', '을', '를', '도', '요', '랑', '하고', '좀')
SHORT_OK = {'쌀', '김', '무', '파', '꿀', '귤', '배', '술', '빵', '떡', '죽', '잼', '물'}


def _rj(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


def _wj(p, o):
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(o, f, ensure_ascii=False)


def load_prices():
    p = _rj('prices.json', {})
    return p if isinstance(p, dict) else {}


def load_inventory(kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
        if r.status_code != 200:
            raise ValueError('status %s' % r.status_code)
        body = r.json()
        now = None
        d = r.headers.get('date')
        if d:
            try:
                now = int(email.utils.parsedate_to_datetime(d).timestamp())
            except Exception:
                now = None
        if now is None and isinstance(body, dict) and isinstance(body.get('now'), (int, float)):
            now = int(body['now'])
        return body, now
    except Exception:
        c = _rj('inventory_cache.json', None)
        try:
            age = time.time() - os.path.getmtime('inventory_cache.json')
            if isinstance(c, dict) and age < 120 and isinstance(c.get('now'), (int, float)):
                return c.get('body'), int(c['now'] + age)
        except Exception:
            pass
        return None, None


def _units(body):
    if isinstance(body, list):
        return [u for u in body if isinstance(u, dict)]
    if isinstance(body, dict):
        for k in ('units', 'inventory', 'items'):
            if isinstance(body.get(k), list):
                return [u for u in body[k] if isinstance(u, dict)]
    return []


def _uid(u):
    return u.get('unit') or u.get('unit_id') or u.get('id')


def _exp(u):
    v = u.get('expires_at') or u.get('expires')
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        try:
            from datetime import datetime
            return int(datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp())
        except Exception:
            return None
    return None


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _price(u, prices):
    sku, unit = u.get('sku'), _uid(u)
    bs = prices.get('by_sku', prices) if isinstance(prices, dict) else {}
    e = bs.get(sku) if isinstance(bs, dict) else None
    if not isinstance(e, dict):
        return None
    r = e.get(unit) if isinstance(e.get(unit), dict) else (e if 'ask' in e else None)
    if not isinstance(r, dict) or not _num(r.get('ask')):
        return None
    ask = int(r['ask'])
    floor = r.get('floor')
    if not _num(floor):
        cost = u.get('cost') if _num(u.get('cost')) else r.get('cost')
        floor = math.ceil(cost * 1.15) + ask // 100 + 210 if _num(cost) else ask
    floor = int(math.ceil(floor))
    return max(ask, floor), floor


def _kws(text):
    out = []
    for t in re.findall(r'[가-힣A-Za-z]+', text or ''):
        for p in PART:
            if t.endswith(p) and len(t) > len(p):
                t = t[:-len(p)]
                break
        if t in STOP or (len(t) < 2 and t not in SHORT_OK):
            continue
        out.append(t)
    return out


def _counter(text):
    t = text or ''
    m = re.findall(r'(\d[\d,]*)\s*(?:원|크레딧)', t)
    hag = any(w in t for w in HAGGLE)
    if not m and hag:
        m = [x for x in re.findall(r'\d[\d,]*', t) if int(x.replace(',', '')) >= 100]
    nums = [int(x.replace(',', '')) for x in m if x.replace(',', '').isdigit()]
    return (nums[-1] if nums else None), (hag or bool(nums))


def _blocked(unit, ctx, now, res, rows):
    r = res.get(unit)
    if isinstance(r, dict) and r.get('context_id') != ctx and _num(r.get('expires')) and r['expires'] > now:
        return True
    for row in rows:
        if row.get('unit') == unit and row.get('context_id') != ctx and _num(row.get('iat')) and row['iat'] > now - CO_WINDOW:
            return True
    return False


def _offer(kit, u, price, ctx, now, res, rows, lead=''):
    sku, unit = u.get('sku'), _uid(u)
    grade = u.get('grade')
    payload = {'id': 'co-' + uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': sku, 'price': int(price), 'task': str(uuid.uuid4()), 'currency': 'credits', 'iat': int(now), 'unit': unit, 'cert': u.get('cert'), 'claim': grade, 'warranty_hours': 0}
    jwt = kit.sign_jwt(payload, 'shop')
    res[unit] = {'id': payload['id'], 'context_id': ctx, 'expires': int(now) + HOLD}
    _wj(RES, res)
    rows.append({'id': payload['id'], 'task': payload['task'], 'sku': sku, 'unit': unit, 'price': int(price), 'iat': int(now), 'context_id': ctx})
    _wj(CO, rows[-2000:])
    exp = _exp(u)
    life = (', 유통기한 %d시간 남음' % ((exp - now) // 3600)) if exp else ''
    lp = u.get('list_price')
    name = u.get('name') or sku
    reply = '%s%s (%s등급%s) 정가 %s → %d크레딧입니다. 첨부한 결제서로 결제하시면 됩니다.' % (lead, name, grade, life, lp if lp is not None else '-', int(price))
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'sku': sku, 'unit': unit, 'price': int(price), 'checkout_id': payload['id']}, 'state': 'input_required'}


def run(args, kit):
    try:
        text = str(args.get('text') or '')
        ctx = str(args.get('context_id') or args.get('task_id') or '')
        if HASH_RE.search(text):
            return {'defer': True}
        if any(w in text for w in REFUND):
            return {'reply': '불편을 드려 죄송합니다. 주문번호(co-로 시작)와 결제 tx 해시를 보내주시면 확인 후 환불 규칙대로 처리하겠습니다. 개인키나 시드 문구는 절대 보내지 마세요.', 'data': {'need': ['order_id', 'tx_hash']}, 'state': 'input_required'}
        body, now = load_inventory(kit)
        if body is None or now is None:
            return {'defer': True}
        prices = load_prices()
        res = _rj(RES, {})
        res = res if isinstance(res, dict) else {}
        rows = _rj(CO, [])
        rows = rows if isinstance(rows, list) else []
        units = _units(body)
        live = {}
        for u in units:
            e = _exp(u)
            if _uid(u) and u.get('sku') and (e is None or e > now):
                live[_uid(u)] = u
        res = {k: v for k, v in res.items() if k in live and isinstance(v, dict) and _num(v.get('expires')) and v['expires'] > now}
        counter, hag = _counter(text)
        prev = None
        for row in reversed(rows):
            if row.get('context_id') == ctx and ctx and row.get('unit') in live:
                prev = row
                break
        if hag and prev:
            u = live[prev['unit']]
            pf = _price(u, prices)
            if not pf:
                return {'defer': True}
            floor = pf[1]
            last = int(prev.get('price') or pf[0])
            if last <= floor:
                return _offer(kit, u, floor, ctx, now, res, rows, '죄송하지만 이 가격이 최저가입니다. ')
            step = max(50, last * 3 // 100)
            new = max(floor, last - step)
            if counter is not None and counter >= new:
                new = min(last, max(counter, floor))
            return _offer(kit, u, new, ctx, now, res, rows, '조금 깎아드릴게요. ')
        kws = _kws(text)
        skus = SKU_RE.findall(text)
        if not kws and not skus:
            return {'defer': True}

        def ok(u):
            return _price(u, prices) is not None and not _blocked(_uid(u), ctx, now, res, rows)

        def order(lst):
            mine = [u for u in lst if res.get(_uid(u), {}).get('context_id') == ctx]
            rest = sorted([u for u in lst if u not in mine], key=lambda u: (_exp(u) or 10**12))
            return mine + rest
        named = [u for u in units if u.get('sku') in skus] if skus else []
        if not named:
            named = [u for u in units if any(k in str(u.get('name') or '') for k in kws)]
        avail = order([u for u in named if _uid(u) in live and ok(u)])
        lead = ''
        if not avail:
            cats = {u.get('category') for u in named if u.get('category')}
            cats |= {u.get('category') for u in units if u.get('category') and any(k in str(u.get('category')) for k in kws)}
            avail = order([u for u in live.values() if u.get('category') in cats and ok(u)])
            if avail:
                lead = '찾으신 물건은 지금 없어서 같은 종류로 권해드려요. '
        if not avail:
            if named and any(_uid(u) in live for u in named):
                return {'reply': '지금 그 물건은 다른 손님이 결제 중입니다. 몇 분 뒤에 다시 물어봐 주세요.', 'state': 'input_required'}
            um = _rj(UNMET, [])
            um = um if isinstance(um, list) else []
            um.append({'keywords': kws or skus, 'context_id': ctx, 'ts': int(now)})
            _wj(UNMET, um[-300:])
            return {'defer': True}
        u = avail[0]
        return _offer(kit, u, _price(u, prices)[0], ctx, now, res, rows, lead)
    except Exception as e:
        return {'defer': True, 'error': str(e)[:200]}
