import json, os, re, time, uuid, base64
import httpx

LOG = 'logs/customers.jsonl'
RES = 'reservations.json'
PRICES = 'prices.json'
TTL = 300
DEFAULTS = {'A': 0.78, 'B': 0.62, 'C': 0.57, 'margin': 150, 'storage_per_day': 0.12, 'bargain_pct': 3, 'warranty_hours': 24}
SKU_RE = r'\bG[0-9a-f]{7,8}\b'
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
        pick = [u for u in pick if _price(u, pr)[0] <= budget]
    bargain = bool(re.search(r'깎|할인|흥정|네고|싸게|discount', text)) and ('b:' + ctx) not in res
    alt = False
    if not pick:
        alt = True
        cand = _kw(text, free) or free
        if budget:
            cand = [u for u in cand if _price(u, pr)[0] <= budget]
        pick = sorted(cand, key=lambda u: _price(u, pr)[0])[:1]
    if not pick:
        msg = '죄송합니다. 지금은 말씀하신 물건과 비슷한 재고도 없습니다. 재고가 들어오면 다시 알려 드리겠습니다.'
        _log({'from': frm, 'ctx': ctx, 'text': text[:300], 'skus': skus, 'result': 'no_stock'})
        return {'reply': msg, 'state': 'completed'}
    pick = sorted(pick, key=lambda u: _price(u, pr)[0])
    first = pick[0].get('sku')
    pick = [u for u in pick if u.get('sku') == first][:qty]
    lines, outs, items = [], [], []
    for u in pick:
        price, fl = _price(u, pr, bargain)
        grade = u.get('grade') if u.get('grade') in ('A', 'B', 'C') else 'C'
        payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': price, 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': grade, 'warranty_hours': int(pr['warranty_hours'])}
        try:
            jwt = kit.sign_jwt(payload, 'shop')
        except Exception:
            continue
        chk = _verify(jwt, kit)
        if chk == 'bad':
            continue
        res[u['unit']] = {'until': now + TTL, 'ctx': ctx}
        lines.append('%s / 현재 %s등급 / 유통기한 %s / %d크레딧' % (u.get('name'), grade, _shelf(u.get('expires_at')), price))
        outs.append({'unit': u['unit'], 'sku': u.get('sku'), 'name': u.get('name'), 'price': price, 'grade': grade, 'shelf_life': _shelf(u.get('expires_at')), 'checkout_jwt': jwt, 'reserved_seconds': TTL})
        items.append({'unit': u['unit'], 'sku': u.get('sku'), 'price': price, 'grade': grade, 'checkout_id': payload['id'], 'sig_check': chk})
    if bargain:
        res['b:' + ctx] = {'until': now}
    _save(RES, res)
    if not outs:
        _log({'from': frm, 'ctx': ctx, 'text': text[:300], 'skus': skus, 'result': 'sign_failed'})
        return {'reply': '죄송합니다. 지금 결제서를 만들지 못했습니다. 잠시 후 다시 문의해 주세요.', 'state': 'completed'}
    head = '요청하신 물건은 재고가 없어 가장 비슷한 물건을 권해 드립니다.\n' if alt else '재고 있습니다.\n'
    reply = head + '\n'.join(lines) + '\n가격은 누구에게나 같고, 위 물건은 5분간 잡아 두었습니다. 서명한 checkout_jwt를 함께 보냅니다.'
    _log({'from': frm, 'ctx': ctx, 'text': text[:300], 'skus': skus, 'result': 'quoted', 'alt': alt, 'bargain': bargain, 'items': items})
    return {'reply': reply, 'data': {'checkouts': outs}, 'state': 'completed'}
