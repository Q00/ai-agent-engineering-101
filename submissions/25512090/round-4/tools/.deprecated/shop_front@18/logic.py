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
    out = {'checkout_id': cid, 'checkout_jwt': jwt, 'price': int(price), 'unit': u.get('unit')}
    return out, None

def _verify(cid, receipt):
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid or r.get('id') == cid), None)
    if rec is None:
        return {'ok': False, 'reason': 'unknown checkout_id'}
    if rec.get('status') != 'issued':
        return {'ok': False, 'reason': 'checkout status is ' + str(rec.get('status'))}
    if receipt.get('shop') != SHOP:
        return {'ok': False, 'reason': 'receipt shop mismatch'}
    if receipt.get('unit') != rec.get('unit') or receipt.get('sku') != rec.get('sku'):
        return {'ok': False, 'reason': 'receipt unit or sku mismatch'}
    try:
        if int(receipt.get('amount')) != int(rec.get('price')):
            return {'ok': False, 'reason': 'receipt amount mismatch'}
    except Exception:
        return {'ok': False, 'reason': 'receipt amount unreadable'}
    if not receipt.get('tx_hash'):
        return {'ok': False, 'reason': 'receipt has no tx_hash'}
    rec['status'] = 'sold'
    rec['order'] = receipt.get('order')
    rec['tx_hash'] = receipt.get('tx_hash')
    _save(shape, recs)
    return {'ok': True, 'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'amount': rec.get('price')}

def _reply(text, state='input_required', data=None):
    out = {'reply': text, 'state': state}
    if data is not None:
        out['data'] = data
    return out

def run(args, kit):
    args = args or {}
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}

    if data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        res = _verify(str(data['checkout_id']).strip(), data['receipt'])
        if res.get('ok'):
            return _reply('결제가 확인되어 판매가 완료되었습니다. 감사합니다.', 'completed', res)
        return _reply('결제 확인에 실패했습니다: ' + res.get('reason', ''), 'rejected', res)

    units = _units(kit)
    if units is None:
        return _reply('지금 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.')
    shape, recs = _load()
    busy = _held(recs)
    groups = _groups([u for u in units if u.get('unit') not in busy])
    if not text or text.startswith('['):
        return _reply(_lines(groups, _prices(kit) or {}))

    g = _match(text, _groups(units))
    buying = any(w in text for w in BUY_WORDS)
    if g is None:
        return _reply('어떤 물건을 찾으시는지 알려 주세요. 현재 재고는 목록으로 보여 드릴 수 있습니다.')
    prices = _prices(kit) or {}
    if not buying:
        free = _free(units, g['sku'], busy)
        p = prices.get(g['sku'])
        if free <= 0:
            return _reply('%s은(는) 지금 판매 가능한 재고가 없습니다.' % g['name'])
        return _reply('%s: 가격 %s원, 판매 가능 %d개입니다. 구매하시려면 말씀해 주세요.' % (g['name'], p if p is not None else '문의', free))
    out, err = _issue(kit, g['sku'], units, prices)
    if err:
        return _reply(err)
    return _reply('%s 결제 준비가 되었습니다. 가격 %s원, 1시간 동안 물건을 잡아 둡니다. 결제 증빙을 보내 주시면 판매를 확정합니다.' % (g['name'], out['price']), 'input_required', out)
