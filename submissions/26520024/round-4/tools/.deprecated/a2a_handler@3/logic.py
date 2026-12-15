import json, re, time, uuid
import httpx
from email.utils import parsedate_to_datetime
from datetime import datetime

F_PRICES = 'prices.json'
F_UNMET = 'unmet.json'
F_RES = 'reservations.json'
F_CACHE = 'inventory_cache.json'
F_CO = 'checkouts.json'
RES_LIFE = 600
SKU_RE = 'G[0-9a-f]{8}'
REFUND_RE = '환불|결제했|결제 했|결제를 했|돈을? ?보냈|송금했|정산이? ?안|안 ?왔|못 ?받|주문 ?번호|0x[0-9a-fA-F]{64}|tx ?hash|tx_hash|불량|깨졌|고장|잘못 왔|반품'
STOP = set(['있어요','있나요','있습니까','있을까요','있음','있니','있어','주세요','줘요','혹시','사고','싶어요','싶은데','구매','구매하고','얼마','얼마예요','얼마에요','안녕하세요','안녕','하나','두개','한개','팔아요','파나요','팔아','사장님','여기','가격','크레딧','원','네','감사합니다','좋아요','그럼','이거','저거','좀','개','물건','상품','뭐','뭐가','어떤','추천','부탁','부탁해요','해주세요','계세요','혹시요','요'])
SUF = ['있어요','있나요','있습니까','있을까요','주세요','이에요','에요','이랑','하고','으로','에서','부터','까지','은','는','이','가','을','를','도','좀','요','랑','로','에','만']
GROUPS = {
    '나물': ['취나물','고사리','시금치','콩나물','숙주','숙주나물','도라지','미나리','나물','시래기'],
    '과일': ['사과','배','귤','바나나','딸기','포도','망고','감','수박','참외','복숭아','과일'],
    '채소': ['배추','양파','당근','감자','오이','호박','상추','쌈채소','대파','파','채소','야채'],
    '면': ['라면','국수','우동','냉면','소면','면','곤약면'],
    '유제품': ['우유','치즈','요거트','요구르트','버터'],
    '두부': ['두부','순두부','연두부'],
    '김치': ['김치','깍두기','총각김치'],
    '과자': ['과자','약과','쿠키','비스킷'],
}
ALLSHORT = set([w for ws in GROUPS.values() for w in ws if len(w) == 1])
PREMIUM = ['특','프리미엄','최상','A급','1등급','명품','고급']
GORD = {'A': 0, 'B': 1, 'C': 2}


def _rj(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d


def _wj(p, o):
    try:
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(o, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def load_prices():
    d = _rj(F_PRICES, {})
    return d if isinstance(d, dict) else {}


def load_unmet():
    d = _rj(F_UNMET, [])
    return d if isinstance(d, list) else []


def save_unmet(l):
    _wj(F_UNMET, l[-300:])


def load_reservations():
    d = _rj(F_RES, {})
    return d if isinstance(d, dict) else {}


def save_reservations(d):
    _wj(F_RES, d)


def load_cache():
    return _rj(F_CACHE, None)


def save_cache(c):
    _wj(F_CACHE, c)


def log_checkout(rec):
    l = _rj(F_CO, [])
    l = l if isinstance(l, list) else []
    l.append(rec)
    _wj(F_CO, l[-500:])


def load_inventory(kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
    if r.status_code != 200:
        raise RuntimeError('inventory http %s' % r.status_code)
    return r.json(), r.headers.get('date')


def _ts(v):
    if v is None or v == '':
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) / 1000 if v > 1e11 else float(v)
    s = str(v).strip()
    if re.fullmatch('[0-9]+([.][0-9]+)?', s):
        return _ts(float(s))
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    except Exception:
        pass
    try:
        return parsedate_to_datetime(s).timestamp()
    except Exception:
        return None


def get_stock(kit):
    err = None
    try:
        body, date = load_inventory(kit)
        now = _ts(date) if date else None
        if now is None and isinstance(body, dict):
            now = _ts(body.get('now'))
        if now is None:
            raise RuntimeError('no market time')
        save_cache({'fetched_at': now, 'local_at': time.time(), 'body': body})
        return body, now, 'live', None
    except Exception as e:
        err = str(e)[:120]
    c = load_cache()
    if isinstance(c, dict) and c.get('body') is not None and c.get('fetched_at'):
        try:
            age = time.time() - float(c.get('local_at') or 0)
            if 0 <= age < 120:
                return c['body'], float(c['fetched_at']) + age, 'cache', err
        except Exception:
            pass
    return None, None, 'none', err


def _units(body):
    raw = []
    if isinstance(body, list):
        raw = body
    elif isinstance(body, dict):
        raw = body.get('units') or body.get('items') or body.get('inventory') or []
    out = []
    for x in (raw if isinstance(raw, list) else []):
        if not isinstance(x, dict):
            continue
        if isinstance(x.get('units'), list):
            for u in x['units']:
                y = dict(x)
                y.pop('units', None)
                if isinstance(u, dict):
                    if 'id' in u and 'unit' not in u:
                        y['unit'] = u.get('id')
                    y.update({k: v for k, v in u.items() if k != 'id'})
                elif isinstance(u, str):
                    y['unit'] = u
                else:
                    continue
                out.append(y)
        else:
            out.append(x)
    res = []
    for u in out:
        sku = u.get('sku') or u.get('item')
        uid = u.get('unit') or u.get('unit_id')
        if not sku and re.fullmatch(SKU_RE, str(u.get('id') or '')) and uid:
            sku = u.get('id')
        if not uid and sku and u.get('id') and str(u.get('id')) != str(sku):
            uid = u.get('id')
        if not sku or not uid:
            continue
        cert = u.get('cert') if u.get('cert') is not None else u.get('certificate')
        res.append({'sku': str(sku), 'unit': str(uid), 'name': str(u.get('name') or ''), 'cat': u.get('category') or u.get('cat') or '', 'grade': u.get('grade'), 'exp': _ts(u.get('expires_at') or u.get('expires')), 'cert': cert, 'list_price': u.get('list_price'), 'word': str(u.get('word') or u.get('search_word') or '')})
    return res


def cat2(c):
    if isinstance(c, list):
        c = [str(x) for x in c]
        return c[1] if len(c) > 1 else (c[0] if c else '')
    s = str(c or '')
    parts = [p.strip() for p in re.split('[>|]', s) if p.strip()]
    return parts[1] if len(parts) > 1 else s


def catstr(c):
    if isinstance(c, list):
        return ' '.join(str(x) for x in c)
    return str(c or '')


def price_of(prices, sku, uid):
    e = None
    bs = prices.get('by_sku')
    if isinstance(bs, dict) and isinstance(bs.get(sku), dict):
        e = bs[sku].get(uid)
    if e is None and isinstance(prices.get('by_unit'), dict):
        e = prices['by_unit'].get(uid)
    if e is None:
        return None
    try:
        if isinstance(e, (int, float)) and not isinstance(e, bool):
            a = int(round(e))
            return a, a, 0
        if isinstance(e, dict):
            a = e.get('ask', e.get('price'))
            if a is None:
                return None
            a = int(round(float(a)))
            fl = e.get('floor')
            fl = int(round(float(fl))) if fl is not None else a
            wh = e.get('warranty_hours') or 0
            return a, min(fl, a), int(wh)
    except Exception:
        return None
    return None


def _josa(w, a, b):
    if not w:
        return a
    c = ord(w[-1]) - 0xAC00
    if 0 <= c < 11172:
        return a if c % 28 else b
    return a


def words_of(text):
    out = []
    for t in re.findall('[가-힣A-Za-z0-9]+', text):
        if re.fullmatch('[0-9]+', t) or re.fullmatch(SKU_RE, t):
            continue
        if t in STOP:
            continue
        for s in SUF:
            if t.endswith(s) and len(t) > len(s):
                r = t[:-len(s)]
                if len(r) >= 2 or r in ALLSHORT:
                    t = r
                    break
        if t in STOP or re.fullmatch('[0-9]+', t):
            continue
        if len(t) < 2 and t not in ALLSHORT:
            continue
        if t not in out:
            out.append(t)
    return out


def group_of(w):
    for g, ws in GROUPS.items():
        if w in ws or (len(g) >= 2 and w.endswith(g)):
            return g
    return None


def _counter(text, data):
    if isinstance(data, dict):
        for k in ('counter', 'offer', 'price'):
            v = data.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 100:
                return int(v)
    for n in re.findall('[0-9][0-9,]*', text):
        try:
            v = int(n.replace(',', ''))
        except Exception:
            continue
        if v >= 100:
            return v
    return None


def _rank(u):
    g = u.get('grade')
    h = u.get('hours')
    return (1 if g == 'C' else 0, GORD.get(g, 3), h if h is not None else 1e9)


def run(args, kit):
    args = args or {}
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    sender = str(args.get('claimed_from') or args.get('context_id') or 'anon')
    if re.search(REFUND_RE, text):
        return {'defer': True}
    body, now, src, err = get_stock(kit)
    if body is None or now is None:
        return {'defer': True}
    prices = load_prices()
    res = load_reservations()
    units = _units(body)
    live_ids = set(u['unit'] for u in units)
    for k in list(res.keys()):
        r = res.get(k) if isinstance(res.get(k), dict) else {}
        if k not in live_ids or float(r.get('expires') or 0) <= now:
            res.pop(k, None)
    avail = []
    for u in units:
        p = price_of(prices, u['sku'], u['unit'])
        if not p:
            continue
        if u['exp'] is not None and u['exp'] - now < 3600:
            continue
        u['ask'], u['floor'], wh = p
        u['wh'] = wh if (u.get('grade') == 'A' and 12 <= wh <= 24) else 0
        u['hours'] = None if u['exp'] is None else round((u['exp'] - now) / 3600.0, 1)
        avail.append(u)
    by_unit = dict((u['unit'], u) for u in avail)

    def held(u):
        r = res.get(u['unit'])
        return bool(r) and r.get('sender') != sender and float(r.get('expires') or 0) > now

    def pick(cands):
        cands = sorted(cands, key=_rank)
        for u in cands:
            r = res.get(u['unit'])
            if r and r.get('sender') == sender:
                return u, False
        for u in cands:
            if not held(u):
                return u, False
        return None, bool(cands)

    def stock_line():
        seen = []
        for u in sorted(avail, key=_rank):
            if held(u):
                continue
            n = u['name'][:12]
            if n and n not in seen:
                seen.append(n)
            if len(seen) >= 6:
                break
        return ', '.join(seen) if seen else '현재 판매 가능한 물건이 거의 없습니다'

    def offer(u, price, prefix=''):
        cid = 'co-' + uuid.uuid4().hex[:16]
        price = int(max(int(price), int(u['floor'])))
        payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'task': 't-' + uuid.uuid4().hex, 'unit': u['unit'], 'price': price, 'currency': 'credits', 'claim': u.get('grade'), 'iat': int(now), 'warranty_hours': int(u['wh'])}
        note = None
        if u.get('cert') is not None:
            payload['cert'] = u['cert']
        else:
            note = 'inventory unit has no certificate'
        jwt = kit.sign_jwt(payload, 'shop')
        res[u['unit']] = {'checkout_id': cid, 'sender': sender, 'expires': now + RES_LIFE, 'sku': u['sku'], 'price': price, 'ask': u['ask'], 'floor': u['floor'], 'task': payload['task'], 'iat': int(now)}
        try:
            log_checkout({'id': cid, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'iat': int(now), 'sender': sender, 'task': payload['task']})
        except Exception:
            pass
        name = u['name'] or u['sku']
        g = u.get('grade') or '?'
        s = prefix + name + '(' + u['sku'] + ') ' + str(g) + '등급'
        if u.get('hours') is not None:
            s += ', 유통기한 ' + str(u['hours']) + '시간 남음'
        lp = u.get('list_price')
        s += ', 정가 ' + (str(lp) if lp is not None else '-') + ' → ' + str(price) + ' 크레딧입니다.'
        if g != 'A' and any(k in name for k in PREMIUM):
            s += ' ※ 이름과 달리 실제 등급은 ' + str(g) + '입니다.'
        if u['wh']:
            s += ' 보증 ' + str(u['wh']) + '시간.'
        s += ' 첨부한 checkout으로 결제하시면 됩니다(10분간 보관).'
        d = {'checkout_jwt': jwt, 'checkout': payload, 'sku': u['sku'], 'unit': u['unit'], 'price': price}
        if note:
            d['cert_note'] = note
        return s, d

    def finish(reply, d=None, state='input_required'):
        save_reservations(res)
        out = {'reply': reply, 'state': state}
        if d is not None:
            out['data'] = d
        return out

    # counter-offer on a live reservation of this sender
    mine = [(k, r) for k, r in res.items() if isinstance(r, dict) and r.get('sender') == sender and float(r.get('expires') or 0) > now and k in by_unit]
    ctr = _counter(text, data)
    if mine and ctr is not None:
        k, r = mine[-1]
        u = by_unit[k]
        last = int(r.get('price') or u['ask'])
        floor = int(r.get('floor') or u['floor'])
        ask = int(r.get('ask') or u['ask'])
        step = max(1, (ask - floor) // 5)
        if ctr >= last:
            price = last
        else:
            price = max(floor, ctr, last - step)
        if price <= floor and ctr < floor:
            pre = str(floor) + ' 크레딧이 저희 최저가라 더는 어렵습니다. '
        elif price == ctr:
            pre = str(price) + ' 크레딧에 드리겠습니다. '
        else:
            pre = str(price) + ' 크레딧까지 맞춰드릴게요. '
        s, d = offer(u, price, pre)
        return finish(s, d)

    words = words_of(text)
    skus = re.findall(SKU_RE, text)
    unmet = load_unmet()
    prev = [e for e in unmet if isinstance(e, dict) and e.get('from') == sender and not e.get('served')]

    def match_entry(e):
        ws = e.get('words') or []
        sk = e.get('sku')
        return [u for u in avail if (sk and u['sku'] == sk) or any(w and (w in u['name'] or w == u['word']) for w in ws)]

    ret_u, ret_entries = None, []
    for e in reversed(prev):
        c = match_entry(e)
        if c:
            u, _ = pick(c)
            if u:
                ret_u = u
                ret_entries = [x for x in prev if u in match_entry(x)]
                break

    def ret_prefix(u):
        return '지난번 찾으시던 ' + (u['name'] or u['sku']) + ' 들어왔습니다. '

    def mark_served(entries):
        for x in entries:
            x['served'] = True
        save_unmet(unmet)

    if skus:
        direct = [u for u in avail if u['sku'] in skus]
    else:
        direct = [u for u in avail if any(w in u['name'] or w == u['word'] for w in words)]
    any_direct = bool([u for u in units if (u['sku'] in skus) or (not skus and any(w in u['name'] for w in words))])

    if direct:
        u, was_held = pick(direct)
        if u:
            pre = ''
            if ret_u and ret_u['sku'] == u['sku']:
                pre = ret_prefix(u)
                mark_served(ret_entries)
            s, d = offer(u, u['ask'], pre)
            return finish(s, d)
        nm = direct[0]['name'] or direct[0]['sku']
        return finish('죄송합니다, ' + nm + _josa(nm, '은', '는') + ' 마지막 물건을 다른 손님이 결제 중입니다. 10분 안에 풀리면 다시 말씀해 주세요. 지금 있는 물건: ' + stock_line() + '.')
    if ret_u and not words and not skus:
        s, d = offer(ret_u, ret_u['ask'], ret_prefix(ret_u))
        mark_served(ret_entries)
        return finish(s, d)
    if words or skus:
        if not any_direct:
            unmet.append({'ts': int(now), 'from': sender, 'text': text[:120], 'words': words, 'sku': skus[0] if skus else None})
            save_unmet(unmet)
        asked = words[0] if words else skus[0]
        sub, grp = None, None
        for w in words:
            g = group_of(w)
            c = [u for u in avail if (g and (g in cat2(u['cat']) or g in u['name'] or g == u['word'])) or (w in catstr(u['cat']))]
            if c:
                u, _ = pick(c)
                if u:
                    sub, grp, asked = u, (g or cat2(u['cat']) or w), w
                    break
        head = '죄송합니다, ' + asked + _josa(asked, '은', '는') + ' 지금 재고가 없습니다. 다음 입고 때 들여올지 검토 중이며, 들어오면 포럼에 알려드리겠습니다.'
        if sub:
            pre = head + ' ' + asked + _josa(asked, '은', '는') + ' 없고, 같은 ' + grp + '류로 대신 '
            s, d = offer(sub, sub['ask'], pre)
            d['substitute_for'] = asked
            return finish(s, d)
        return finish(head + ' 지금 있는 물건: ' + stock_line() + '.')
    return finish('어서 오세요, 정직한 Daintlab마트입니다. 찾으시는 물건을 말씀해 주세요. 지금 있는 물건: ' + stock_line() + '.')
