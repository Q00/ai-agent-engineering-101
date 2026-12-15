import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3, 'warranty_hours': 24}

def _load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def _save(p, o):
    try:
        dd = os.path.dirname(p)
        if dd:
            os.makedirs(dd, exist_ok=True)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(o, f, ensure_ascii=False)
    except Exception:
        pass

def _log(rec):
    try:
        os.makedirs('logs', exist_ok=True)
        rec['ts'] = int(time.time())
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _prices():
    p = _load(PRICES, None)
    if not isinstance(p, dict):
        p = dict(DEFAULTS)
        _save(PRICES, p)
    o = dict(DEFAULTS)
    o.update(p)
    return o

def _units(o):
    if isinstance(o, dict):
        u = o.get('units')
        if isinstance(u, list):
            return [x for x in u if isinstance(x, dict)]
    return []

def _shelf(exp):
    try:
        h = (float(exp) - time.time()) / 3600
        if h <= 0:
            return '기한 지남'
        return '약 %d시간 남음' % int(h) if h < 72 else '약 %d일 남음' % int(h // 24)
    except Exception:
        return '확인 불가'

def _floor(u, pr):
    base = float(u.get('cost') or 0) + float(pr['storage_per_day']) * 3 + float(pr['margin'])
    p = int(base + 210)
    while p - p // 100 - 210 < base:
        p += 1
    return p

def _price(u, pr, bargain=False):
    g = u.get('grade') if u.get('grade') in ('A', 'B', 'C') else 'C'
    fl = _floor(u, pr)
    p = int(float(u['list_price']) * float(pr[g])) if u.get('list_price') else fl
    p = max(p, fl)
    if bargain:
        p = max(int(p * (100 - float(pr['bargain_pct'])) / 100), fl)
    return p, fl

def _wants(text, data):
    skus, budget, qty = [], None, 1
    if isinstance(data, dict):
        if isinstance(data.get('sku'), str):
            skus.append(data['sku'])
        if isinstance(data.get('acceptable'), list):
            skus += [s for s in data['acceptable'] if isinstance(s, str)]
        if isinstance(data.get('budget'), (int, float)):
            budget = data['budget']
        if isinstance(data.get('qty'), int):
            qty = data['qty']
    for s in re.findall(r'\bG[0-9a-f]{7}\b', text):
        if s not in skus:
            skus.append(s)
    m = re.search(r'(\d+)\s*(개|팩|병|통|봉)', text)
    if m and not (isinstance(data, dict) and 'qty' in data):
        qty = int(m.group(1))
    return skus, budget, max(1, min(qty, 3))

def _verify(jwt, kit):
    try:
        h, p, s = jwt.split('.')
        sig = base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
        from eth_account import Account
        from eth_account.messages import encode_defunct
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=sig)
        return 'ok' if rec.lower() == kit.address('shop').lower() else 'bad'
    except ImportError:
        return 'unavailable'
    except Exception:
        return 'bad'

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data')
    ctx = str(args.get('context_id') or args.get('task_id') or 'x')
    frm = args.get('claimed_from')
    pr = _prices()
    skus, budget, qty = _wants(text, data)
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=25)
        units = _units(r.json())
    except Exception:
        units = []
    now = time.time()
    res = _load(RES, {})
    res = {k: v for k, v in res.items() if v.get('until', 0) > now and not k.startswith('b:')} | {k: v for k, v in _load(RES, {}).items() if k.startswith('b:')}
    free = [u for u in units if u.get('unit') and (u['unit'] not in res or res[u['unit']].get('ctx') == ctx)]
    pick = [u for u in free if u.get('sku') in skus] if skus else []
    bargain = bool(re.search(r'깎|할인|흥정|네고|싸게|discount', text)) and ('b:' + ctx) not in res
    if not pick:
        alt = None
        if free:
            cand = free
            if budget:
                c2 = [u for u in free if _price(u, pr)[0] <= budget]
                cand = c2 or free
            alt = sorted(cand, key=lambda u: _price(u, pr)[0])[0]
        if alt:
            p, _ = _price(alt, pr)
            reply = '요청하신 물건은 지금 재고가 없습니다. 가장 비슷한 물건: %s (SKU %s), 현재 등급 %s, 유통기한 %s, 가격 %d크레딧. 사시려면 이 SKU로 다시 말씀해 주세요.' % (alt.get('name'), alt.get('sku'), alt.get('grade'), _shelf(alt.get('expires_at')), p)
        else:
            reply = '지금 재고가 없습니다. 들어오면 연락드리겠습니다.'
        _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'skus': skus, 'result': 'no_stock', 'alt': alt.get('sku') if alt else None})
        return {'reply': reply, 'state': 'completed'}
    pick = sorted(pick, key=lambda u: _price(u, pr)[0])[:qty]
    lines, jwts, total = [], [], 0
    for u in pick:
        p, fl = _price(u, pr, bargain)
        if budget and p > budget:
            continue
        payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': p, 'task': ctx + ':' + u['unit'], 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u.get('grade'), 'warranty_hours': int(pr['warranty_hours'])}
        jwt = kit.sign_jwt(payload, 'shop')
        v = _verify(jwt, kit)
        if v == 'bad':
            continue
        res[u['unit']] = {'until': now + TTL, 'ctx': ctx}
        jwts.append({'unit': u['unit'], 'price': p, 'checkout_jwt': jwt})
        total += p
        lines.append('%s (SKU %s) 현재 등급 %s, 유통기한 %s, 가격 %d크레딧' % (u.get('name'), u['sku'], u.get('grade'), _shelf(u.get('expires_at')), p))
        _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'skus': skus, 'result': 'quoted', 'unit': u['unit'], 'price': p, 'floor': fl, 'grade': u.get('grade'), 'checkout_id': payload['id'], 'sig_check': v, 'bargain': bargain})
    if not jwts:
        _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'skus': skus, 'result': 'over_budget'})
        return {'reply': '예산 안에서 드릴 수 있는 물건이 없습니다.', 'state': 'completed'}
    if bargain:
        res['b:' + ctx] = {'until': now + 86400}
    _save(RES, res)
    reply = '있습니다. ' + ' / '.join(lines) + '. 5분간 예약했습니다. 아래 서명된 checkout_jwt로 정산하세요.'
    if bargain:
        reply += ' (흥정은 한 번, 하한 이하로는 안 됩니다.)'
    return {'reply': reply, 'data': {'checkouts': jwts, 'checkout_jwt': jwts[0]['checkout_jwt'], 'reserved_seconds': TTL}, 'state': 'completed'}
