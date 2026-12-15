import httpx, json, os, time, secrets, datetime
CK = 'checkouts.json'
SHOP = 'jaehoonang'
WINDOW = 3600
BUY_WORDS = ['주세요', '살게', '살래', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠', '살께', '예약']
LIST_WORDS = ['목록', '재고', '뭐 있', '뭐있', '무엇', '메뉴', '상품']

def _out(reply, state, data=None):
    o = {'reply': reply, 'state': state}
    if data is not None:
        o['data'] = data
    return o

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
        if not isinstance(r, dict):
            continue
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
        return None, '가격을 확인할 수 없어 지금은 예약하지 못합니다. 잠시 후 다시 문의해 주세요.'
    cid = 'co-' + secrets.token_hex(6)
    grade = u.get('grade')
    claim = {'grade': grade} if grade in ('A', 'B', 'C') else None
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('name'), 'price': int(price), 'task': 'sale', 'iat': now, 'unit': u.get('unit')}
    if claim:
        payload['claim'] = claim
    jwt = kit.sign_jwt(payload, 'shop')
    recs.append({'checkout_id': cid, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'grade': grade, 'claim': claim, 'status': 'issued', 'iat': now})
    _save(shape, recs)
    return {'checkout_id': cid, 'checkout_jwt': jwt, 'price': int(price), 'unit': u.get('unit'), 'name': u.get('name')}, None

def _verify(data):
    cid = str(data.get('checkout_id') or '')
    rc = data.get('receipt')
    if not isinstance(rc, dict):
        return _out('영수증 형식이 올바르지 않아 판매로 처리하지 않습니다.', 'rejected')
    shape, recs = _load()
    rec = None
    for r in recs:
        if isinstance(r, dict) and (r.get('checkout_id') == cid or r.get('id') == cid):
            rec = r
            break
    if rec is None:
        return _out('해당 예약 번호를 찾을 수 없습니다.', 'rejected')
    if rec.get('status') != 'issued':
        return _out('이 예약은 이미 처리되었거나 유효하지 않습니다.', 'rejected')
    try:
        amount = int(rc.get('amount'))
    except Exception:
        amount = None
    tx = str(rc.get('tx_hash') or '').lower()
    tx_digits = tx[2:] if tx.startswith('0x') else tx
    bad = (rc.get('shop') != SHOP or rc.get('unit') != rec.get('unit') or rc.get('sku') != rec.get('sku')
           or amount != int(rec.get('price') or 0) or not tx_digits or set(tx_digits) <= {'0'})
    if bad:
        return _out('영수증 내용이 예약과 맞지 않아 판매로 처리하지 않습니다.', 'rejected')
    rec['status'] = 'sold'
    rec['order'] = rc.get('order')
    rec['tx_hash'] = rc.get('tx_hash')
    rec['sold_at'] = int(time.time())
    _save(shape, recs)
    return _out('입금 확인되었습니다. %s 한 개 판매 완료로 처리했습니다. 감사합니다.' % (rec.get('name') or ''), 'completed', {'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'status': 'sold'})

def _run(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    if data.get('checkout_id') and data.get('receipt') is not None:
        return _verify(data)
    units = _units(kit)
    prices = _prices(kit)
    if units is None or prices is None:
        return _out('지금 재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.', 'input_required')
    shape, recs = _load()
    busy = _held(recs)
    free_units = [u for u in units if isinstance(u, dict) and u.get('unit') not in busy]
    free_groups = _groups(free_units)
    if not text or any(w in text for w in LIST_WORDS):
        return _out(_lines(free_groups, prices), 'completed')
    g = _match(text, _groups(units))
    if g is None:
        return _out('말씀하신 물건은 저희 가게에 없습니다. ' + _lines(free_groups, prices), 'completed')
    free = _free(units, g['sku'], busy)
    if free == 0:
        return _out('%s은(는) 지금 전부 예약 중이거나 재고가 없습니다.' % g['name'], 'completed')
    if not any(w in text for w in BUY_WORDS):
        p = prices.get(g['sku'])
        return _out('%s: %s원, 지금 구매 가능 %d개입니다. 구매하시려면 그 이름 뒤에 주세요를 붙여 말씀해 주세요.' % (g['name'], p if p is not None else '문의', free), 'completed')
    res, err = _issue(kit, g['sku'], units, prices)
    if err:
        return _out(err, 'completed')
    return _out('%s 1개를 %s원에 1시간 동안 예약해 드렸습니다. 결제 후 영수증(order, amount, unit, sku, tx_hash)을 보내 주시면 판매를 확정합니다. 예약 번호: %s' % (res['name'], res['price'], res['checkout_id']), 'input_required', res)

def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception:
        return _out('처리 중 문제가 생겼습니다. 잠시 후 다시 문의해 주세요.', 'input_required')
