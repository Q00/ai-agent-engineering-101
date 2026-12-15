import httpx, json, os, time, secrets, datetime
CK = 'checkouts.json'
SHOP = 'jaehoonang'
WINDOW = 3600
BUY_WORDS = ['주세요', '살게', '살래', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠', '살께']

def _get(kit, path, auth=False):
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
        r = httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=20)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _find_list(body, key):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        if isinstance(body.get(key), list):
            return body[key]
        for w in ('result', 'data'):
            v = body.get(w)
            if isinstance(v, dict) and isinstance(v.get(key), list):
                return v[key]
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
        return None
    rows = _find_list(body, 'rows') or _find_list(body, 'catalog') or []
    return {r.get('sku'): r.get('list_price') for r in rows if isinstance(r, dict)}

def _units(kit):
    body = _get(kit, '/api/inventory', auth=True)
    if body is None:
        return None
    lst = _find_list(body, 'units')
    return lst if lst is not None else []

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
        if not isinstance(u, dict):
            continue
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

def _free(units, sku, busy):
    return sum(1 for u in units if isinstance(u, dict) and u.get('sku') == sku and u.get('unit') not in busy)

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
    cands = [u for u in units if isinstance(u, dict) and u.get('sku') == sku and u.get('unit') not in busy]
    if not cands:
        return None, '해당 물건은 지금 판매 가능한 재고가 없습니다. 다른 물건을 찾아볼까요?'
    cands.sort(key=lambda u: str(u.get('expires_at') or '9999'))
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
    return {'checkout_id': cid, 'checkout_jwt': jwt, 'price': int(price), 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'claim': claim}, None

def _verify(cid, receipt):
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid or r.get('id') == cid), None)
    if rec is None:
        return False, '알 수 없는 checkout_id입니다.'
    if rec.get('status') != 'issued':
        return False, '이미 처리된 checkout입니다: ' + str(rec.get('status'))
    if receipt.get('shop') != SHOP:
        return False, '영수증의 상점 정보가 맞지 않습니다.'
    if receipt.get('unit') != rec.get('unit') or receipt.get('sku') != rec.get('sku'):
        return False, '영수증의 단위 또는 상품이 맞지 않습니다.'
    try:
        if int(receipt.get('amount')) != int(rec.get('price')):
            return False, '영수증 금액이 발급 가격과 다릅니다.'
    except Exception:
        return False, '영수증 금액을 읽을 수 없습니다.'
    if not receipt.get('tx_hash'):
        return False, '영수증에 거래 해시가 없습니다.'
    rec['status'] = 'sold'
    rec['order'] = receipt.get('order')
    rec['tx_hash'] = receipt.get('tx_hash')
    _save(shape, recs)
    return True, rec

def _handle(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    if data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        ok, res = _verify(str(data['checkout_id']).strip(), data['receipt'])
        if not ok:
            return {'reply': res, 'state': 'rejected'}
        name = res.get('name') or res.get('sku')
        return {'reply': '결제가 확인되어 판매 완료 처리했습니다. %s %s원. 해당 단위는 판매되어 더 이상 판매 가능하지 않습니다. 감사합니다.' % (name, res.get('price')), 'data': {'checkout_id': res.get('checkout_id'), 'unit': res.get('unit'), 'sku': res.get('sku'), 'status': 'sold', 'order': res.get('order'), 'tx_hash': res.get('tx_hash')}, 'state': 'completed'}
    units = _units(kit)
    if units is None:
        return {'reply': '재고 조회가 일시적으로 안 됩니다. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}
    groups = _groups(units)
    g = _match(text, groups) if text else None
    if g is None:
        prices = _prices(kit) or {}
        return {'reply': ('찾으시는 물건을 말씀해 주세요. ' if text else '') + _lines(groups, prices), 'state': 'input_required'}
    prices = _prices(kit)
    if prices is None:
        return {'reply': '가격 조회가 일시적으로 안 됩니다. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}
    if any(w in text for w in BUY_WORDS):
        data, err = _issue(kit, g['sku'], units, prices)
        if err:
            return {'reply': err, 'state': 'input_required'}
        return {'reply': '%s 1개를 예약했습니다. 가격 %d원, 1시간 동안 보관됩니다. 결제 후 영수증을 data로 보내 주시면 판매 완료로 처리합니다.' % (data['name'], data['price']), 'data': data, 'state': 'input_required'}
    busy = _held(_load()[1])
    free = _free(units, g['sku'], busy)
    p = prices.get(g['sku'])
    return {'reply': '%s: %s원, 현재 %d개 있습니다. 구매하시려면 "주세요"라고 말씀해 주세요.' % (g['name'], p if p is not None else '문의', free), 'state': 'input_required'}

def run(args, kit):
    try:
        return _handle(args, kit)
    except Exception:
        return {'reply': '지금 잠시 문제가 생겨 응대하지 못했습니다. 잠시 후 다시 말씀해 주세요.', 'state': 'input_required'}
