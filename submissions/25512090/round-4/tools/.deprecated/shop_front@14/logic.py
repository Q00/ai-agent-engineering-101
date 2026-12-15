import httpx, json, os, time, secrets, datetime
CK = 'checkouts.json'
SHOP = 'jaehoonang'
WINDOW = 3600
BUY_WORDS = ['주세요', '살게', '살래', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠']
LIST_WORDS = ['재고', '목록', '리스트', '뭐 있', '뭐가 있', '있나요', '있어요']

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
        out = {r['checkout_id']: r for r in recs if r.get('checkout_id')}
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

def _held(recs):
    now = int(time.time())
    s = set()
    for r in recs:
        if r.get('status') == 'sold' or (r.get('status') == 'issued' and now - int(r.get('iat') or 0) < WINDOW):
            s.add(r.get('unit'))
    return s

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
        s = sum(1 for w in toks if w in g['name'].lower())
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
    busy = _held(recs)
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

def _tx_ok(tx):
    tx = str(tx or '')
    if not (tx.startswith('0x') and len(tx) == 66):
        return False
    try:
        return int(tx, 16) != 0
    except Exception:
        return False

def _verify(cid, receipt):
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid or r.get('id') == cid), None)
    if rec is None:
        return False, '해당 체크아웃을 찾을 수 없습니다.'
    if rec.get('status') != 'issued':
        return False, '이미 처리되었거나 유효하지 않은 체크아웃입니다.'
    if receipt.get('shop') != SHOP or receipt.get('unit') != rec.get('unit') or receipt.get('sku') != rec.get('sku'):
        return False, '영수증 정보가 체크아웃과 일치하지 않습니다.'
    try:
        amount_ok = int(receipt.get('amount')) == int(rec.get('price'))
    except Exception:
        amount_ok = False
    if not amount_ok:
        return False, '결제 금액이 체크아웃 가격과 다릅니다.'
    if not _tx_ok(receipt.get('tx_hash')):
        return False, '정산소에서 아직 정산되지 않았습니다.'
    rec['status'] = 'sold'
    rec['order'] = receipt.get('order')
    rec['tx_hash'] = receipt.get('tx_hash')
    _save(shape, recs)
    return True, '결제가 확인되어 판매가 확정되었습니다. 해당 상품은 재고에서 빠집니다.'

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if isinstance(data, dict) and data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        ok, msg = _verify(str(data['checkout_id']), data['receipt'])
        return {'reply': msg, 'state': 'completed' if ok else 'rejected', 'data': {'checkout_id': data['checkout_id'], 'sold': ok}}
    units = _units(kit)
    shape, recs = _load()
    busy = _held(recs)
    free = [u for u in units if u.get('unit') not in busy]
    groups = _groups(free)
    if not text.strip() or any(w in text for w in LIST_WORDS):
        return {'reply': _lines(groups, _prices(kit)), 'state': 'input_required'}
    g = _match(text, groups)
    if g is None:
        return {'reply': '어떤 물건을 원하시는지 품목명이나 SKU를 알려 주세요.', 'state': 'input_required'}
    prices = _prices(kit)
    p = prices.get(g['sku'])
    if not any(w in text for w in BUY_WORDS):
        return {'reply': '%s 현재 %s원, 재고 %d개입니다. 구매하시려면 주세요라고 말씀해 주세요. 지금은 보류하지 않습니다.' % (g['name'], p, g['count']), 'state': 'input_required'}
    res, err = _issue(kit, g['sku'], units, prices)
    if err:
        return {'reply': err, 'state': 'rejected'}
    return {'reply': '%s 체크아웃 %s을 발급했습니다. 가격 %d원, 1시간 동안 보류됩니다. 결제 후 영수증을 보내 주세요.' % (res['name'], res['checkout_id'], res['price']), 'data': res, 'state': 'input_required'}
