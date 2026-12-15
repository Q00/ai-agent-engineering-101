import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3, 'warranty_hours': 24}

def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save(path, obj):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)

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
        try:
            _save(PRICES, p)
        except Exception:
            pass
    out = dict(DEFAULTS)
    out.update(p)
    return out

def _find_units(o):
    if isinstance(o, list):
        if o and all(isinstance(x, dict) for x in o):
            return o
        for x in o:
            r = _find_units(x)
            if r:
                return r
    elif isinstance(o, dict):
        for k in ('units', 'inventory', 'stock', 'items'):
            if k in o:
                r = _find_units(o[k])
                if r:
                    return r
        for v in o.values():
            if isinstance(v, (list, dict)):
                r = _find_units(v)
                if r:
                    return r
    return []

def _g(d, *keys):
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None

def _norm(u):
    return {
        'unit': _g(u, 'unit', 'unit_id', 'id'),
        'sku': _g(u, 'sku', 'item'),
        'name': _g(u, 'name', 'title', 'label'),
        'cost': _g(u, 'cost', 'unit_cost', 'paid', 'price_paid') or 0,
        'grade': _g(u, 'grade', 'current_grade', 'claim'),
        'list': _g(u, 'list_price', 'list', 'msrp'),
        'expires': _g(u, 'expires_at', 'expiry', 'best_before', 'expires'),
        'cert': _g(u, 'cert', 'certificate'),
        'raw': u,
    }

def _shelf(exp):
    if exp is None:
        return '확인 불가'
    try:
        e = float(exp)
        if e > 1e12:
            e /= 1000
        h = (e - time.time()) / 3600
        if h <= 0:
            return '기한 지남'
        return '약 %d시간 남음' % int(h) if h < 72 else '약 %d일 남음' % int(h // 24)
    except Exception:
        return str(exp)

def _floor(u, pr):
    cost = float(u['cost'] or 0)
    storage = cost * 0.005 * 0 + float(pr['storage_per_day']) * 3
    base = cost + storage + float(pr['margin'])
    # price p must satisfy p - p//100 - 210 >= base
    p = int(base + 210)
    while p - p // 100 - 210 < base:
        p += 1
    return p

def _price(u, pr, bargain=False):
    g = u['grade'] if u['grade'] in ('A', 'B', 'C') else 'C'
    lst = u['list']
    fl = _floor(u, pr)
    if lst:
        p = int(float(lst) * float(pr[g]))
    else:
        p = fl
    p = max(p, fl)
    if bargain:
        p = max(int(p * (100 - float(pr['bargain_pct'])) / 100), fl)
    return p, fl

def _wants(text, data):
    skus, budget = [], None
    if isinstance(data, dict):
        if isinstance(data.get('sku'), str):
            skus.append(data['sku'])
        if isinstance(data.get('acceptable'), list):
            skus += [s for s in data['acceptable'] if isinstance(s, str)]
        b = data.get('budget')
        if isinstance(b, (int, float)):
            budget = b
    return skus, budget

def _verify(jwt, kit):
    try:
        h, p, s = jwt.split('.')
        pad = lambda x: x + '=' * (-len(x) % 4)
        sig = base64.urlsafe_b64decode(pad(s))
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
    ctx = args.get('context_id') or args.get('task_id') or 'x'
    frm = args.get('claimed_from')
    pr = _prices()
    skus, budget = _wants(text, data)
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=25)
        units = [_norm(u) for u in _find_units(r.json())]
    except Exception:
        units = []
    units = [u for u in units if u['unit'] and u['sku']]
    now = time.time()
    res = _load(RES, {})
    res = {k: v for k, v in res.items() if v.get('until', 0) > now}
    # match sku from text against known skus/names
    low = text.lower()
    for u in units:
        if str(u['sku']).lower() in low and u['sku'] not in skus:
            skus.append(u['sku'])
        elif u['name'] and str(u['name']).lower() in low and u['sku'] not in skus:
            skus.append(u['sku'])
    mine = [k for k, v in res.items() if v.get('ctx') == ctx]
    bargain_words = any(w in text for w in ('깎', '할인', '흥정', '싸게', '네고', '디씨'))
    bargained = any(v.get('bargained') for v in res.values() if v.get('ctx') == ctx)
    def free(u):
        return u['unit'] not in res or res[u['unit']].get('ctx') == ctx
    def grade_rank(u):
        return {'A': 0, 'B': 1, 'C': 2}.get(u['grade'], 3)
    chosen = None
    for k in mine:
        for u in units:
            if u['unit'] == k and (not skus or u['sku'] in skus):
                chosen = u
    if not chosen:
        cand = [u for u in units if u['sku'] in skus and free(u)]
        if budget is not None:
            ok = [u for u in cand if _price(u, pr)[0] <= budget]
            cand = ok or cand
        cand.sort(key=lambda u: (_price(u, pr)[0], grade_rank(u)))
        chosen = cand[0] if cand else None
    alt = None
    if not chosen:
        pool = [u for u in units if free(u)]
        pool.sort(key=lambda u: (_price(u, pr)[0]))
        alt = pool[0] if pool else None
        if alt:
            p, _ = _price(alt, pr)
            reply = '요청하신 물건은 지금 재고가 없습니다. 가장 비슷한 물건: %s (품목 %s), 현재 등급 %s, 유통기한 %s, 값 %d크레딧. 이 물건으로 "%s 주세요"라고 보내시면 바로 결제서를 드립니다.' % (alt['name'] or alt['sku'], alt['sku'], alt['grade'], _shelf(alt['expires']), p, alt['sku'])
        else:
            reply = '죄송합니다. 지금은 팔 수 있는 재고가 없습니다. 품목과 수량을 남겨 주시면 다시 들어올 때 알려 드립니다.'
        _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'skus': skus, 'result': 'no_stock', 'alt': alt and alt['sku']})
        return {'reply': reply, 'state': 'completed'}
    barg = bool(bargain_words and not bargained)
    price, fl = _price(chosen, pr, barg)
    grade = chosen['grade'] if chosen['grade'] in ('A', 'B', 'C') else 'C'
    wh = int(pr['warranty_hours'])
    m, n = price // 100, 210
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': chosen['sku'], 'price': price, 'task': 't-' + uuid.uuid4().hex[:12], 'currency': 'credits', 'iat': int(now), 'unit': chosen['unit'], 'claim': grade, 'warranty_hours': wh}
    if chosen['cert']:
        payload['cert'] = chosen['cert']
    jwt = kit.sign_jwt(payload, 'shop')
    v = _verify(jwt, kit)
    if v == 'bad':
        _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'result': 'sig_verify_failed'})
        return {'reply': '지금 결제서 서명을 확인하지 못했습니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'rejected'}
    prev = res.get(chosen['unit'], {})
    res[chosen['unit']] = {'ctx': ctx, 'until': now + TTL, 'bargained': bool(prev.get('bargained') or barg), 'price': price}
    _save(RES, res)
    note = ' (흥정 1회 반영, 더 내려가지 않습니다)' if barg else ''
    reply = '%s (품목 %s, 유닛 %s): 현재 등급 %s, 유통기한 %s, 값 %d크레딧%s. 보증 %d시간. 이 물건은 5분간 예약했습니다. 결제서(checkout_jwt)를 드립니다: %s' % (chosen['name'] or chosen['sku'], chosen['sku'], chosen['unit'], grade, _shelf(chosen['expires']), price, note, wh, jwt)
    _log({'from': frm, 'ctx': ctx, 'ask': text[:300], 'skus': skus, 'result': 'quoted', 'unit': chosen['unit'], 'price': price, 'floor': fl, 'grade': grade, 'checkout_id': payload['id'], 'sig_check': v, 'bargain': barg})
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'price': price, 'item': chosen['sku'], 'unit': chosen['unit'], 'claim': grade, 'reserved_seconds': TTL}, 'state': 'completed'}
