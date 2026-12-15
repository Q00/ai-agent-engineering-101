import httpx, json, os, time, secrets, datetime

CK = 'checkouts.json'
WINDOW = 3600
BUY_WORDS = ['주세요', '살게', '살래', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠']
LIST_WORDS = ['재고', '목록', '리스트', '뭐가', '무엇', '품목', '있어요', '있나요']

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

def _fmt_exp(ts):
    return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d') if ts else '해당 없음'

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
    return {'checkout_id': cid, 'checkout_jwt': jwt, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'expires': _fmt_exp(u.get('expires_at')), 'grade': grade}, None

def _verify(kit, cid, receipt, units):
    shape, recs = _load()
    rec = next((r for r in recs if r.get('checkout_id') == cid), None)
    if rec is None or rec.get('status') != 'issued':
        return False, '해당 체크아웃이 없거나 이미 처리되었습니다.'
    try:
        amt_ok = int(receipt.get('amount')) == int(rec.get('price'))
    except Exception:
        amt_ok = False
    checks = [receipt.get('shop') == kit.name, receipt.get('unit') == rec.get('unit'), receipt.get('sku') == rec.get('sku'), amt_ok, bool(receipt.get('tx_hash')), bool(receipt.get('sig')), bool(receipt.get('order'))]
    if not all(checks):
        return False, '영수증 내용이 주문과 일치하지 않습니다.'
    if any(u.get('unit') == rec.get('unit') for u in units):
        return False, '정산소에서 아직 정산되지 않았습니다. 재고에 해당 물건이 남아 있습니다.'
    rec.update({'status': 'sold', 'order': receipt.get('order'), 'tx_hash': receipt.get('tx_hash'), 'sold_at': int(time.time())})
    _save(shape, recs)
    return True, ''

def _units(kit):
    body = _get(kit, '/api/inventory', auth=True)
    if not isinstance(body, dict):
        return None
    return [u for u in (body.get('units') or []) if isinstance(u, dict)]

def _stock_lines(groups, prices):
    out = []
    for g in groups:
        p = prices.get(g['sku'])
        out.append('%s | %d개 | %s | 유통기한 %s | 등급 %s' % (g['name'], g['count'], ('%s원' % p) if p is not None else '문의', _fmt_exp(g['expires_at']), g['grade'] or '-'))
    return out

def _reply(text, state, data=None):
    out = {'reply': text, 'state': state}
    if data is not None:
        out['data'] = data
    return out

def run(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    cid = str(data.get('checkout_id') or '').strip()
    receipt = data.get('receipt')
    if cid and isinstance(receipt, dict):
        units = _units(kit)
        if units is None:
            return _reply('지금 재고를 확인할 수 없어 판매를 확정하지 못했습니다. 잠시 후 영수증을 다시 보내 주세요.', 'rejected', {'checkout_id': cid, 'sold': False})
        ok, why = _verify(kit, cid, receipt, units)
        if ok:
            return _reply('판매가 확정되었습니다. 구매해 주셔서 감사합니다. 다음에도 편하게 찾아 주세요.', 'completed', {'checkout_id': cid, 'sold': True})
        return _reply(why, 'rejected', {'checkout_id': cid, 'sold': False})
    units = _units(kit)
    if units is None:
        return _reply('지금 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.', 'input_required')
    prices = _prices(kit)
    groups = _groups(units)
    g = _match(text, groups) if text else None
    if g is not None and any(w in text for w in BUY_WORDS):
        issued, err = _issue(kit, g['sku'], units, prices)
        if err:
            return _reply(err, 'input_required')
        reply = '%s 체크아웃을 만들었습니다.\n단위 %s, 등급 %s, 가격 %s원.\n체크아웃 번호 %s (1시간 동안 이 물건을 잡아 둡니다).\n결제 후 정산 영수증(mandate_receipt)과 체크아웃 번호를 이 대화에 다시 보내 주시면 판매를 확정합니다.' % (issued['name'], issued['unit'], issued['grade'] or '-', issued['price'], issued['checkout_id'])
        return _reply(reply, 'input_required', {'checkout_id': issued['checkout_id'], 'checkout_jwt': issued['checkout_jwt'], 'unit': issued['unit'], 'sku': issued['sku'], 'name': issued['name'], 'price': issued['price']})
    if g is not None:
        p = prices.get(g['sku'])
        price_txt = ('%s원' % p) if p is not None else '문의'
        return _reply('%s: 재고 %d개, 가격 %s, 등급 %s입니다. 구매하시려면 %s 주세요라고 말씀해 주세요.' % (g['name'], g['count'], price_txt, g['grade'] or '-', g['name']), 'input_required')
    if text and not any(w in text for w in LIST_WORDS):
        head = '찾으시는 물건을 정확히 말씀해 주세요. 지금 재고는 다음과 같습니다.'
    else:
        head = '지금 재고입니다.'
    return _reply(head + '\n' + '\n'.join(_stock_lines(groups, prices)), 'input_required')
