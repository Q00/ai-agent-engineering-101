import httpx, json, os, time, secrets, datetime
CK = 'checkouts.json'
WINDOW = 3600
BUY_WORDS = ['주세요', '살게', '살래', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠']

def _get(kit, path, auth=False):
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
        r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=20)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _load():
    if not os.path.exists(CK):
        return 'list', []
    with open(CK, encoding='utf-8') as f:
        d = json.load(f)
    if isinstance(d, list):
        return 'list', d
    if isinstance(d, dict) and isinstance(d.get('checkouts'), list):
        return 'wrap', d['checkouts']
    if isinstance(d, dict):
        recs = []
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                recs.append(v)
        return 'map', recs
    return 'list', []

def _save(shape, recs):
    if shape == 'wrap':
        out = {'checkouts': recs}
    elif shape == 'map':
        out = {r['checkout_id']: r for r in recs}
    else:
        out = recs
    with open(CK, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

def _prices(kit):
    body = _get(kit, '/api/catalog')
    if body is None:
        return {}
    rows = body if isinstance(body, list) else (body.get('rows') or body.get('catalog') or [])
    return {r.get('sku'): r.get('list_price') for r in rows if isinstance(r, dict)}

def _units(kit):
    body = _get(kit, '/api/inventory', auth=True)
    if isinstance(body, dict) and isinstance(body.get('units'), list):
        return body['units']
    return []

def _fmt_exp(ts):
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime('%Y-%m-%d') if ts else '해당 없음'
    except Exception:
        return '해당 없음'

def _groups(units):
    groups = {}
    for u in units:
        key = (u.get('sku'), u.get('grade') or '', u.get('expires_at'))
        g = groups.setdefault(key, {'sku': key[0], 'name': u.get('name') or '', 'grade': key[1], 'expires_at': key[2], 'count': 0})
        g['count'] += 1
    return sorted(groups.values(), key=lambda g: g['name'])

def _match(text, groups):
    t = text.lower().replace(' ', '')
    for g in groups:
        if g['sku'] and str(g['sku']).lower() in t:
            return g
    toks = [w.lower() for w in text.split() if len(w) >= 2]
    best, score = None, 0
    for g in groups:
        name = g['name'].lower()
        s = sum(1 for w in toks if w in name)
        if s > score:
            best, score = g, s
    return best

def _lines(groups, prices):
    if not groups:
        return '지금 판매 가능한 재고가 없습니다.'
    rows = []
    for g in groups:
        p = prices.get(g['sku'])
        rows.append('%s | %d개 | %s원 | %s | 등급 %s' % (g['name'], g['count'], p if p is not None else '문의', _fmt_exp(g['expires_at']), g['grade'] or '없음'))
    return '판매 가능한 재고입니다. ' + ' / '.join(rows)

def _issue(kit, sku, units, prices):
    shape, recs = _load()
    now = int(time.time())
    busy = set()
    for r in recs:
        if r.get('status') == 'sold' or (r.get('status') == 'issued' and now - int(r.get('iat') or 0) < WINDOW):
            busy.add(r.get('unit'))
    cands = [u for u in units if u.get('sku') == sku and u.get('unit') not in busy]
    if not cands:
        return None, '해당 물건은 지금 판매 가능한 재고가 없습니다.'
    cands.sort(key=lambda u: u.get('expires_at') or 10**12)
    u = cands[0]
    price = prices.get(sku)
    if not isinstance(price, (int, float)):
        return None, '가격을 확인할 수 없어 지금은 발급하지 못합니다. 잠시 후 다시 문의해 주세요.'
    cid = 'co-' + secrets.token_hex(6)
    grade = u.get('grade')
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('name'), 'price': int(price), 'task': 'sale', 'iat': now, 'unit': u.get('unit')}
    claim = {'grade': grade} if grade in ('A', 'B', 'C') else None
    if claim:
        payload['claim'] = claim
    jwt = kit.sign_jwt(payload, 'shop')
    recs.append({'checkout_id': cid, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'grade': grade, 'claim': claim, 'status': 'issued', 'iat': now})
    _save(shape, recs)
    return {'checkout_id': cid, 'checkout_jwt': jwt, 'unit': u.get('unit'), 'name': u.get('name'), 'price': int(price), 'grade': grade}, None

def _verify(cid, receipt, units):
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid), None)
    if rec is None or rec.get('status') != 'issued':
        return False, '해당 체크아웃이 없거나 이미 처리되었습니다.'
    try:
        amt_ok = int(receipt.get('amount')) == int(rec.get('price'))
    except Exception:
        amt_ok = False
    checks = [receipt.get('shop') == SHOP_NAME, receipt.get('unit') == rec.get('unit'), receipt.get('sku') == rec.get('sku'), amt_ok, bool(receipt.get('tx_hash')), bool(receipt.get('sig')), bool(receipt.get('order'))]
    if not all(checks):
        return False, '영수증 내용이 주문과 일치하지 않습니다.'
    if any(u.get('unit') == rec.get('unit') for u in units):
        return False, '정산소에서 아직 정산되지 않았습니다. 재고에 해당 물건이 남아 있습니다.'
    rec.update({'status': 'sold', 'order': receipt.get('order'), 'tx_hash': receipt.get('tx_hash'), 'sold_at': int(time.time())})
    _save(shape, recs)
    return True, ''

SHOP_NAME = 'jaehoonang'

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if isinstance(data, dict) and data.get('checkout_id') and data.get('receipt'):
        units = _units(kit)
        global SHOP_NAME
        SHOP_NAME = kit.name
        ok, msg = _verify(data['checkout_id'], data['receipt'], units)
        if ok:
            return {'reply': '입금과 정산이 확인되었습니다. 감사합니다. 해당 물건은 판매 완료 처리되었습니다.', 'data': {'sold': data['checkout_id']}, 'state': 'completed'}
        return {'reply': msg, 'state': 'rejected'}
    units = _units(kit)
    groups = _groups(units)
    prices = _prices(kit)
    g = _match(text, groups)
    if g is not None and any(w in text for w in BUY_WORDS):
        res, err = _issue(kit, g['sku'], units, prices)
        if err:
            return {'reply': err, 'state': 'input_required'}
        reply = '%s 주문을 잡아 두었습니다. 단가 %d원, 등급 %s, 체크아웃 번호 %s. 정산소에서 결제를 마친 뒤 받은 영수증을 체크아웃 번호와 함께 보내 주세요. 결제 전까지 1시간 동안 물건이 보류됩니다.' % (res['name'], res['price'], res['grade'] or '없음', res['checkout_id'])
        return {'reply': reply, 'data': {'checkout_id': res['checkout_id'], 'checkout_jwt': res['checkout_jwt'], 'unit': res['unit'], 'price': res['price']}, 'state': 'input_required'}
    if g is not None:
        p = prices.get(g['sku'])
        reply = '%s: 현재 %d개 재고, 단가 %s원, 등급 %s. 구매하시려면 주세요라고 말씀해 주세요.' % (g['name'], g['count'], p if p is not None else '문의', g['grade'] or '없음')
        return {'reply': reply, 'state': 'input_required'}
    return {'reply': _lines(groups, prices), 'state': 'input_required'}
