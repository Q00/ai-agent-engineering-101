import httpx, json, os, time, secrets, datetime

CK = 'checkouts.json'
WINDOW = 3600
STOCK_WORDS = ['재고', '뭐', '목록', '종류', '얼마', '가격']

def _get(kit, path, auth=False):
    try:
        headers = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
        r = httpx.get(kit.market.rstrip('/') + path, headers=headers, timeout=20)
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

def run(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    inv = _get(kit, '/api/inventory', auth=True)
    if inv is None:
        return {'reply': '지금은 재고 조회가 안 됩니다. 잠시 후 다시 문의해 주세요.', 'state': 'input_required'}
    units = inv.get('units') or []
    receipt = data.get('receipt')
    if isinstance(receipt, dict):
        cid = str(data.get('checkout_id') or '')
        ok, err = _verify(kit, cid, receipt, units)
        if ok:
            return {'reply': '결제 확인되었습니다. 체크아웃 ' + cid + ' 거래 완료. 해당 물건은 판매 완료되어 재고에서 빠졌습니다. 감사합니다.', 'state': 'completed', 'data': {'checkout_id': cid, 'sold': True}}
        return {'reply': '결제 확인에 실패했습니다. ' + err, 'state': 'input_required', 'data': {'checkout_id': cid, 'sold': False}}
    groups = _groups(units)
    if not groups:
        return {'reply': '지금 판매 가능한 재고가 없습니다.', 'state': 'input_required'}
    prices = _prices(kit)
    hit = _match(text, groups) if text else None
    if hit is not None:
        res, err = _issue(kit, hit['sku'], units, prices)
        if res is None:
            return {'reply': err, 'state': 'input_required'}
        reply = ('주문 접수: ' + res['name'] + ' 1개, ' + str(res['price']) + '크레딧, 유통기한 ' + res['expires'] + ', 등급 ' + str(res['grade'] or '미표기') + '. '
                 '체크아웃 번호 ' + res['checkout_id'] + '. 결제 JWT: ' + res['checkout_jwt'] + ' . '
                 '정산 후 영수증(mandate_receipt)과 체크아웃 번호를 보내 주시면 판매 완료로 확정합니다. 1시간 안에 정산해 주세요.')
        return {'reply': reply, 'state': 'input_required', 'data': res}
    lines = []
    for g in groups[:15]:
        p = prices.get(g['sku'])
        ptxt = str(p) + '크레딧' if isinstance(p, (int, float)) else '가격 확인 중'
        lines.append('- ' + g['name'] + ' (' + str(g['sku']) + ') ' + str(g['count']) + '개, ' + ptxt + ', 유통기한 ' + _fmt_exp(g['expires_at']) + ', 등급 ' + (g['grade'] or '미표기'))
    reply = '현재 재고입니다.\n' + '\n'.join(lines) + '\n원하시는 물건 이름을 말씀해 주시면 바로 체크아웃을 발급합니다.'
    return {'reply': reply, 'state': 'input_required'}
