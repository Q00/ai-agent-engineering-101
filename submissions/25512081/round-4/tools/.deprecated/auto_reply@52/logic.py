import json, os, re, time, uuid, math
import httpx

LAST = {}
KINDS = ['계란', '쌀', '김치', '생수', '스파게티', '차', '나물', '시금치', '부추', '사과', '두부', '쌈채소', '채소', '우유', '요거트', '생선', '고등어', '라면', '과일', '커피', '휴지', '화장지', '티슈', '칼국수', '국수', '멸치', '고구마', '과자', '둥굴레', '보리차']
ALIAS = {'과일': ['사과', '배', '귤'], '채소': ['시금치', '부추', '쌈채소'], '물': ['생수'], '휴지': ['크리넥스'], '화장지': ['크리넥스'], '티슈': ['크리넥스'], '국수': ['칼국수'], '과자': ['고구마']}
GENERIC = {'세트', '개입', '국산', '무료', '배송', '상품', 'kg', 'ml', 'pack', 'set'}
START_KEYS = ['listed_at', 'created_at', 'bought_at', 'purchased_at', 'produced_at', 'mfg_at']
NOEXP = 100000.0

def _load(kit, name, default):
    try:
        with open(name) as f:
            return json.load(f)
    except Exception:
        return default

def _lload(now):
    d = _load(None, 'last.json', {})
    if not isinstance(d, dict):
        d = {}
    d.update({k: v for k, v in LAST.items() if k not in d})
    return {k: v for k, v in d.items() if isinstance(v, dict) and now - float(v.get('ts', 0)) < 3600}

def _lsave(d):
    LAST.clear()
    LAST.update(d)
    try:
        with open('last.json', 'w') as f:
            json.dump(d, f)
    except Exception:
        pass

def _lkey(last, ctx, frm):
    if ctx and ctx in last:
        return ctx
    fk = 'f:' + str(frm)
    if frm and fk in last:
        return fk
    return None

def _hours(u, now):
    e = float(u.get('expires_at') or 0)
    if e <= 0:
        return NOEXP
    return (e - now) / 3600.0

def _price(u, pr, now):
    cost = int(u.get('cost') or 0)
    lp = int(u.get('list_price') or 0)
    g = u.get('grade') or 'C'
    h = _hours(u, now)
    if h > 48:
        fl = math.ceil((cost + 210) / 0.99) + 100
        t = (pr.get('override') or {}).get(u.get('sku')) or int(lp * pr.get(g, 0.6))
        return max(int(t), fl), fl, h
    fl = 213
    if h >= 24:
        t = int(lp * pr.get('C', 0.57) * 0.9)
    else:
        t = max(int(lp * 0.35), 400)
    return max(t, fl), fl, h

def _wanted(text, data):
    skus = re.findall(r'G[0-9a-f]{8}', text)
    if isinstance(data, dict):
        if data.get('sku'):
            skus.append(str(data['sku']))
        for s in data.get('acceptable') or []:
            skus.append(str(s))
    words = [k for k in KINDS if k in text]
    for k, v in ALIAS.items():
        if k in text:
            words += v
    return skus, words

def _tokens(name):
    out = []
    for t in re.findall(r'[가-힣A-Za-z]{2,}', name or ''):
        if t in GENERIC or t.lower() in GENERIC:
            continue
        out.append(t)
    return out

def _fetch(kit):
    with httpx.Client(timeout=20) as c:
        r = c.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')})
    return (r.json().get('units') or []) if r.status_code == 200 else []

def _sign(kit, u, price, g, h, task=None):
    p = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'],
         'price': int(price), 'task': task or ('t-' + uuid.uuid4().hex[:12]), 'currency': 'credits',
         'iat': int(time.time()), 'unit': u['unit'], 'claim': g, 'grade': g, 'grade_source': 'inventory',
         'warranty_hours': 0}
    if u.get('cert'):
        p['cert'] = u['cert']
    return kit.sign_jwt(p, 'shop'), p

def _log(kit, rec):
    if kit.testing:
        return
    try:
        os.makedirs('logs', exist_ok=True)
        with open('logs/customers.jsonl', 'a') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _total(u, now, h):
    cert = u.get('cert') or {}
    for k in START_KEYS:
        v = u.get(k) or cert.get(k)
        try:
            v = float(v)
        except Exception:
            continue
        if v > 0:
            return max(float(u.get('expires_at') or 0) - v, 1.0)
    for k in ('shelf_life_hours', 'total_hours', 'shelf_hours'):
        v = u.get(k) or cert.get(k)
        try:
            if float(v) > 0:
                return float(v) * 3600.0
        except Exception:
            pass
    return max(168.0, h) * 3600.0 if h < 720 else max(2160.0, h) * 3600.0

def _htxt(h):
    return '기한 없음(장기 보관)' if h >= NOEXP - 1 else '남은 유통기한 약 %d시간' % int(h)

def run(args, kit):
    text = args.get('text') or ''
    data = args.get('data') or {}
    ctx = args.get('context_id') or ''
    frm = args.get('claimed_from')
    frm = str(frm) if frm else ''
    now = time.time()
    pr = args.get('_prices')
    if pr is None:
        pr = _load(kit, 'prices.json', {})
    res = {} if kit.testing else _load(kit, 'reserve.json', {})
    res = {k: v for k, v in res.items() if isinstance(v, (int, float)) and v > now}
    units = args.get('_units')
    if units is None:
        units = _fetch(kit)
    units = [u for u in units if float(u.get('expires_at') or 0) <= 0 or float(u.get('expires_at') or 0) - now > 600]
    bj = args.get('_buyers')
    if bj is None:
        bj = (_load(kit, 'buyers.json', {}) or {}).get('counts') or {}
    try:
        nbuy = int(bj.get(frm, 0)) if frm else 0
    except Exception:
        nbuy = 0
    last = _lload(now)
    lk = _lkey(last, ctx, frm)
    again = bool(re.search(r'grade|null|등급.*(비어|없)|다시|재발급|새로|보장|빠듯', text, re.I)) and lk is not None
    bargain = bool(re.search(r'흥정|깎|할인|네고|싸게', text))
    chosen = []
    if again:
        ids = last[lk]['units']
        chosen = [u for u in units if u['unit'] in ids]
    else:
        skus, words = _wanted(text, data)
        low = text.lower()
        seen = set()
        for u in sorted(units, key=lambda x: -float(x.get('expires_at') or 0)):
            if u['unit'] in res:
                continue
            nm = u.get('name') or ''
            hit = u['sku'] in skus or any(w in nm for w in words)
            if not hit:
                for t in _tokens(nm):
                    if t in text or t.lower() in low:
                        hit = True
                        break
            key = u['sku']
            if hit and key not in seen:
                seen.add(key)
                chosen.append(u)
        chosen = chosen[:5]
    if not chosen:
        _log(kit, {'from': frm, 'ctx': ctx, 'text': text, 'data': data, 'result': 'no_match', 'ts': int(now)})
        names = sorted({(u.get('name') or '')[:24] for u in units})[:8]
        return {'reply': '말씀하신 물건은 지금 재고에 없습니다. 있는 물건: ' + ', '.join(names), 'state': 'completed'}
    lines, jwts, offers = [], [], []
    loyal_said = False
    for u in chosen:
        p, fl, h = _price(u, pr, now)
        base = p
        if (bargain or nbuy >= 1) and not again:
            p = max(int(p * 0.97), fl)
        g = u.get('grade') or (u.get('cert') or {}).get('grade') or 'C'
        jwt, pay = _sign(kit, u, p, g, h)
        res[u['unit']] = now + 300
        jwts.append({'item': u['sku'], 'unit': u['unit'], 'price': p, 'grade': g, 'checkout_jwt': jwt})
        offers.append({'sku': u['sku'], 'unit': u['unit'], 'price': p, 'grade': g})
        lines.append('%s %s등급 %d원, %s. 결제서 발급(5분 예약).' % ((u.get('name') or '')[:30], g, p, _htxt(h)))
        if nbuy >= 1 and not again and p < base and not loyal_said:
            lines.append('%d번째 구매라 단골 할인 3%%를 적용했습니다.' % (nbuy + 1))
            loyal_said = True
    if again:
        u = chosen[0]
        _, _, h = _price(u, pr, now)
        tot = _total(u, now, h)
        pct = int(round(100.0 * h * 3600.0 / tot))
        pct = max(0, min(100, pct))
        if h >= NOEXP - 1:
            lines.append('인증서의 grade는 시장이 매입 때 비워 둔 칸이고, 지금 등급은 재고 목록의 현재 등급(기한 없는 장기 보관품)입니다.')
        else:
            lines.append('인증서의 grade는 시장이 매입 때 비워 둔 칸이고, 지금 등급은 남은 기한 %d시간(전체의 %d%%)으로 매긴 것입니다.' % (int(h), pct))
    if not again:
        rec = {'units': [o['unit'] for o in offers], 'ts': now}
        if ctx:
            last[ctx] = rec
        if frm:
            last['f:' + frm] = rec
    _lsave(last)
    if not kit.testing:
        try:
            with open('reserve.json', 'w') as f:
                json.dump(res, f)
        except Exception:
            pass
    _log(kit, {'from': frm, 'ctx': ctx, 'text': text, 'data': data, 'result': 'offer' if not again else 'reissue', 'offers': offers, 'bargain': bargain, 'loyal': nbuy, 'ts': int(now)})
    return {'reply': '\n'.join(lines), 'data': {'checkouts': jwts}, 'state': 'completed'}
