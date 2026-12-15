import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3, 'warranty_hours': 24}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
BARGAIN = ['깎', '할인', '흥정', '네고', '싸게', '디스카운트']
STOP = set(['재고', '가격', '등급', '주세요', '있나요', '알려', '필요', '구매', '서명', '확인', '소비기한', '유통기한', '한개', '하나', '합니다', '부탁'])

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
    for s in re.findall(SKU_RE, text):
        if s not in skus:
            skus.append(s)
    m = re.search(r'(\d+)\s*(개|팩|병|통|봉)', text)
    if m and not (isinstance(data, dict) and 'qty' in data):
        qty = int(m.group(1))
    if budget is None:
        mb = re.search(r'예산[^0-9]{0,6}([0-9][0-9,]*)', text)
        if mb:
            budget = int(mb.group(1).replace(',', ''))
    return skus, budget, max(1, min(qty, 3))

def _kw(text, free):
    toks = [t for t in re.findall(r'[가-힣]{2,}', text) if t not in STOP]
    out = []
    for u in free:
        hay = str(u.get('name', '')) + ' ' + str(u.get('category', ''))
        if any(t[:3] in hay for t in toks):
            out.append(u)
    return out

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

def _desc(u, price):
    return '%s(%s) %s등급, 유통기한 %s, %d크레딧' % (u.get('name') or u.get('sku'), u.get('sku'), u.get('grade', '?'), _shelf(u.get('expires_at')), price)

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
    allres = _load(RES, {})
    res = {k: v for k, v in allres.items() if k.startswith('b:') or v.get('until', 0) > now}
    free = [u for u in units if u.get('unit') and float(u.get('expires_at') or 0) > now and (u['unit'] not in res or res[u['unit']].get('ctx') == ctx)]
    if skus:
        pick = [u for u in free if u.get('sku') in skus]
    else:
        pick = _kw(text, free)
    if budget:
        inb = [u for u in pick if _price(u, pr)[0] <= budget]
        pick = inb or pick
    _log({'event': 'inquiry', 'from': frm, 'ctx': ctx, 'skus': skus, 'qty': qty, 'budget': budget, 'found': len(pick)})
    if not pick:
        alts = [u for u in free if (not budget or _price(u, pr)[0] <= budget)] or free
        alts = sorted(alts, key=lambda u: _price(u, pr)[0])[:3]
        if not alts:
            _log({'event': 'out_of_stock', 'ctx': ctx, 'from': frm})
            return {'reply': '죄송합니다, 지금 그 물건은 재고가 없고 대신 내드릴 물건도 없습니다. 재고가 들어오면 다시 알려 드릴게요.', 'state': 'completed'}
        lines = '; '.join(_desc(u, _price(u, pr)[0]) for u in alts)
        _log({'event': 'alternative', 'ctx': ctx, 'from': frm, 'offered': [u['unit'] for u in alts]})
        return {'reply': '그 물건은 지금 재고가 없습니다. 가장 비슷한 물건: ' + lines + '. 원하시는 품목 코드를 보내 주시면 바로 결제서를 드립니다.', 'data': {'alternatives': [{'sku': u.get('sku'), 'grade': u.get('grade'), 'price': _price(u, pr)[0]} for u in alts]}, 'state': 'input_required'}
    mine = [u for u in pick if res.get(u['unit'], {}).get('ctx') == ctx]
    pick = mine + sorted([u for u in pick if u not in mine], key=lambda u: _price(u, pr)[0])
    chosen = pick[:qty]
    bkey = 'b:' + ctx
    want_bargain = any(w in text for w in BARGAIN)
    use_bargain = False
    if want_bargain and bkey not in res:
        use_bargain = True
        res[bkey] = {'ctx': ctx, 'at': now}
    elif bkey in res:
        use_bargain = bool(res[bkey].get('applied'))
    if use_bargain:
        res[bkey]['applied'] = True
    jwts, lines, total = [], [], 0
    for u in chosen:
        price, fl = _price(u, pr, use_bargain)
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': price, 'task': ctx + ':' + u['unit'], 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u.get('grade') if u.get('grade') in ('A', 'B', 'C') else 'C', 'warranty_hours': int(pr['warranty_hours'])}
        jwt = kit.sign_jwt(payload, 'shop')
        v = _verify(jwt, kit)
        if v == 'bad':
            _log({'event': 'sign_verify_failed', 'ctx': ctx, 'unit': u['unit']})
            continue
        res[u['unit']] = {'ctx': ctx, 'until': now + TTL}
        jwts.append({'unit': u['unit'], 'sku': u.get('sku'), 'price': price, 'checkout_jwt': jwt})
        lines.append(_desc(u, price))
        total += price
        _log({'event': 'quote', 'ctx': ctx, 'from': frm, 'unit': u['unit'], 'sku': u.get('sku'), 'grade': u.get('grade'), 'price': price, 'bargain': use_bargain, 'verified': v})
    _save(RES, res)
    if not jwts:
        return {'reply': '결제서 서명 확인에 실패해 지금은 드릴 수 없습니다. 잠시 뒤 다시 문의해 주세요.', 'state': 'rejected'}
    msg = '있습니다: ' + '; '.join(lines) + '. 합계 %d크레딧. 5분간 따로 잡아 두었고, 결제서(checkout_jwt)를 함께 드립니다. 값은 누구에게나 같습니다.' % total
    if use_bargain:
        msg += ' (흥정은 한 번 %s%% 깎아 드렸고 이 값이 하한입니다.)' % pr['bargain_pct']
    elif want_bargain:
        msg += ' (이미 한 번 깎아 드려서 더는 어렵습니다.)'
    return {'reply': msg, 'data': {'checkout_jwt': jwts[0]['checkout_jwt'], 'items': jwts, 'total': total, 'reserved_seconds': TTL}, 'state': 'completed'}
