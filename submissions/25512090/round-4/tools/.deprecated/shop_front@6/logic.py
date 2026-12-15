import httpx, json, os, time, secrets, datetime

CK = 'checkouts.json'
WINDOW = 3600
NL = chr(10)
STOCK_WORDS = ['재고', '있', '뭐', '가격', '얼마']

def _get(kit, path, auth=False):
    headers = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
    r = httpx.get(kit.market.rstrip('/') + path, headers=headers, timeout=20)
    return r.json() if r.status_code == 200 else None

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
    return list(groups.values())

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
    return {'checkout_id': cid, 'checkout_jwt': jwt, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'expires': _fmt_exp(u.get('expires_at'))}, None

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

def run(args, kit):
    text = (args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    inv = _get(kit, '/api/inventory', auth=True)
    if inv is None:
        return {'reply': '지금은 재고 조회가 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    units = inv.get('units', [])
    receipt = data.get('receipt')
    if isinstance(receipt, dict):
        cid = data.get('checkout_id') or ''
        ok, err = _verify(kit, cid, receipt, units)
        if ok:
            return {'reply': '결제 확인되었습니다. 체크아웃 ' + cid + ' 거래 완료. 해당 물건은 판매 완료되어 재고에서 빠졌습니다. 감사합니다.', 'state': 'completed', 'data': {'checkout_id': cid, 'sold': True}}
        return {'reply': '결제 확인에 실패했습니다. ' + err + ' 영수증과 체크아웃 번호를 다시 확인해 주세요.', 'state': 'input_required'}
    match = None
    for u in units:
        name = u.get('name') or ''
        sku = u.get('sku') or ''
        if (name and name in text) or (sku and sku.lower() in text.lower()):
            match = sku
            break
    if match:
        out, err = _issue(kit, match, units, _prices(kit))
        if err:
            return {'reply': err, 'state': 'input_required'}
        reply = out['name'] + ' 구매 준비되었습니다.' + NL + '판매가 ' + str(out['price']) + '원, 유통기한 ' + out['expires'] + ', 체크아웃 번호 ' + out['checkout_id'] + '.' + NL + '체크아웃 JWT: ' + out['checkout_jwt'] + NL + '이 JWT로 정산소(clearing)에서 결제한 뒤, 받은 영수증(mandate_receipt)을 체크아웃 번호와 함께 보내 주세요.'
        return {'reply': reply, 'state': 'input_required', 'data': {'checkout': out}}
    if any(k in text for k in STOCK_WORDS):
        if not units:
            return {'reply': '지금 재고는 없습니다. 원하시는 물건을 말씀해 주시면 도매에서 구해 드릴 수 있는지 확인해 드리겠습니다.', 'state': 'input_required'}
        prices = _prices(kit)
        lines, rows = [], []
        for g in _groups(units):
            price = prices.get(g['sku'])
            ptxt = ('%d원' % int(price)) if isinstance(price, (int, float)) else '가격 확인 필요'
            lines.append('%s - %d개, 판매가 %s, 유통기한 %s, 등급 %s' % (g['name'], g['count'], ptxt, _fmt_exp(g['expires_at']), g['grade']))
            rows.append({'sku': g['sku'], 'name': g['name'], 'count': g['count'], 'price': price, 'expires': _fmt_exp(g['expires_at']), 'grade': g['grade']})
        return {'reply': '현재 재고입니다.' + NL + NL.join(lines), 'state': 'input_required', 'data': {'stock': rows}}
    return {'reply': '재고 조회, 가격 문의, 구매를 원하시면 물건 이름을 말씀해 주세요.', 'state': 'input_required'}
