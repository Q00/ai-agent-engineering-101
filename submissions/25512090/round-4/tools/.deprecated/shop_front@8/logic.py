import httpx, json, os, time, secrets, datetime

CK = 'checkouts.json'
WINDOW = 3600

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
    rec = None
    for r in recs:
        if r.get('checkout_id') == cid:
            rec = r
    if rec is None or rec.get('status') != 'issued':
        return False, '해당 체크아웃이 없거나 이미 처리되었습니다.'
    checks = [receipt.get('shop') == kit.name, receipt.get('unit') == rec.get('unit'), receipt.get('sku') == rec.get('sku'), receipt.get('amount') == rec.get('price'), bool(receipt.get('tx_hash')), bool(receipt.get('sig')), bool(receipt.get('order'))]
    if not all(checks):
        return False, '영수증 내용이 주문과 일치하지 않습니다.'
    still = [u for u in units if u.get('unit') == rec.get('unit')]
    if still:
        return False, '정산소에서 아직 정산되지 않았습니다. 재고에 해당 물건이 남아 있습니다.'
    rec.update({'status': 'sold', 'order': receipt.get('order'), 'tx_hash': receipt.get('tx_hash'), 'sold_at': int(time.time())})
    _save(shape, recs)
    return True, ''

def _stock_lines(groups, prices):
    out = []
    for g in groups:
        p = prices.get(g['sku'])
        out.append('%s | %d개 | %s | 유통기한 %s | 등급 %s' % (g['name'], g['count'], ('%s원' % p) if p is not None else '문의', _fmt_exp(g['expires_at']), g['grade'] or '-'))
    return out

def run(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    inv = _get(kit, '/api/inventory', auth=True)
    if not isinstance(inv, dict):
        return {'reply': '지금은 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    units = inv.get('units') or []
    if data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        ok, msg = _verify(kit, str(data.get('checkout_id')), data.get('receipt'), units)
        if ok:
            return {'reply': '판매가 확정되었습니다. 이용해 주셔서 감사합니다.', 'state': 'completed'}
        return {'reply': msg, 'state': 'rejected'}
    groups = _groups(units)
    prices = _prices(kit)
    g = _match(text, groups) if text else None
    if g:
        res, err = _issue(kit, g['sku'], units, prices)
        if err:
            return {'reply': err, 'state': 'input_required'}
        reply = '%s 주문서를 발급했습니다. 주문번호 %s, 가격 %d원, 유통기한 %s, 등급 %s. 결제 후 정산 영수증을 함께 보내 주시면 판매를 확정합니다.' % (res['name'], res['checkout_id'], res['price'], res['expires'], res['grade'] or '-')
        return {'reply': reply, 'data': {'checkout_id': res['checkout_id'], 'checkout_jwt': res['checkout_jwt']}, 'state': 'input_required'}
    if not groups:
        return {'reply': '지금 판매 가능한 재고가 없습니다.', 'state': 'input_required'}
    lines = _stock_lines(groups, prices)
    return {'reply': '현재 재고입니다 (항목 | 수량 | 판매가 | 유통기한 | 등급).\n' + '\n'.join(lines), 'state': 'input_required'}
