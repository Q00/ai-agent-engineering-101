import json, os, time, secrets
import httpx
CK = 'checkouts.json'
BUY = ['살게', '살래', '살께', '구매', '구입', '예약', '담아', '주문']
WINDOW = 3600

def _out(reply, state, data=None):
    o = {'reply': reply, 'state': state}
    if data is not None:
        o['data'] = data
    return o

def _get(kit, path, auth=False, params=None):
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
        r = httpx.get(kit.market.rstrip('/') + path, headers=h, params=params, timeout=20)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def _rows(body, key):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        v = body.get(key)
        if isinstance(v, list):
            return v
        for k in ('result', 'data'):
            x = body.get(k)
            if isinstance(x, dict) and isinstance(x.get(key), list):
                return x[key]
    return None

def _load():
    if not os.path.exists(CK):
        return []
    try:
        with open(CK, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return []
    if isinstance(d, list):
        return [r for r in d if isinstance(r, dict)]
    if isinstance(d, dict):
        if isinstance(d.get('checkouts'), list):
            return [r for r in d['checkouts'] if isinstance(r, dict)]
        out = []
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                out.append(v)
        return out
    return []

def _save(recs):
    with open(CK, 'w', encoding='utf-8') as f:
        json.dump(recs, f, ensure_ascii=False, indent=1)

def _cid(r):
    return r.get('checkout_id') or r.get('id')

def _busy(recs):
    now = int(time.time())
    s = set()
    for r in recs:
        st = r.get('status')
        if st == 'sold' or (st == 'issued' and now - int(r.get('iat') or 0) < WINDOW):
            s.add(r.get('unit'))
    return s

def _units(kit):
    rows = _rows(_get(kit, '/api/inventory', auth=True), 'units')
    return None if rows is None else [u for u in rows if isinstance(u, dict)]

def _prices(kit):
    rows = _rows(_get(kit, '/api/catalog', params={'limit': 200}), 'rows')
    return {} if rows is None else {r.get('sku'): r.get('list_price') for r in rows if isinstance(r, dict)}

def _wants_buy(text):
    t = text.replace(' ', '')
    return any(b in t for b in BUY)

def _match(text, units):
    t = text.lower().replace(' ', '')
    for u in units:
        s = str(u.get('sku') or '').lower()
        if s and s in t:
            return [u.get('sku')]
    toks = [w.lower() for w in text.split() if len(w) >= 2]
    score = {}
    for u in units:
        nm = str(u.get('name') or '').lower()
        s = sum(1 for w in toks if w in nm)
        if s > 0:
            score[u.get('sku')] = max(score.get(u.get('sku'), 0), s)
    if not score:
        return []
    best = max(score.values())
    return [k for k, v in score.items() if v == best]

def _name(units, sku):
    for u in units:
        if u.get('sku') == sku:
            return u.get('name') or sku
    return sku

def _free(units, busy, sku):
    c = [u for u in units if u.get('sku') == sku and u.get('unit') not in busy]
    return sorted(c, key=lambda u: str(u.get('expires_at') or '9999'))

def _overview(units, busy, prices):
    g = {}
    for u in units:
        if u.get('unit') in busy:
            continue
        d = g.setdefault(u.get('sku'), {'name': u.get('name') or '', 'n': 0})
        d['n'] += 1
    if not g:
        return _out('지금 판매 가능한 재고가 없습니다.', 'completed')
    rows = [v['name'] + ' ' + str(prices.get(k)) + '원 ' + str(v['n']) + '개' for k, v in g.items()]
    return _out('현재 재고입니다. ' + ' / '.join(rows) + '. 품목 이름을 말씀해 주시면 가격과 수량을 알려 드립니다.', 'input_required')

def _quote(units, busy, prices, sku):
    n = len(_free(units, busy, sku))
    name = _name(units, sku)
    if n == 0:
        return _out(name + '은 지금 남은 재고가 없습니다.', 'completed')
    return _out(name + ' ' + str(prices.get(sku)) + '원, 지금 ' + str(n) + '개 남아 있습니다. 사시려면 살게요라고 말씀해 주세요.', 'input_required')

def _hold(kit, recs, units, prices, sku, busy):
    cands = _free(units, busy, sku)
    name = _name(units, sku)
    if not cands:
        return _out(name + '은 지금 남은 재고가 없습니다.', 'completed')
    price = prices.get(sku)
    if not isinstance(price, (int, float)):
        return _out('가격을 확인할 수 없어 지금은 예약하지 못합니다.', 'input_required')
    u = cands[0]
    now = int(time.time())
    cid = 'co-' + secrets.token_hex(6)
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('name'), 'price': int(price), 'task': 'sale', 'iat': now, 'unit': u.get('unit')}
    if u.get('grade') in ('A', 'B', 'C'):
        payload['claim'] = u.get('grade')
    jwt = kit.sign_jwt(payload, 'shop')
    recs.append({'checkout_id': cid, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'status': 'issued', 'iat': now, 'shop': kit.name, 'shop_url': kit.shop_url, 'order': None, 'tx_hash': None})
    _save(recs)
    return _out(str(u.get('name') or name) + ' ' + str(int(price)) + '원 1개를 1시간 예약했습니다. 결제 후 영수증(tx_hash 포함)을 보내 주시면 판매로 확정합니다. 예약번호 ' + cid + '.', 'input_required', {'checkout_id': cid, 'checkout_jwt': jwt, 'unit': u.get('unit'), 'sku': sku, 'price': int(price)})

def _close(kit, recs, data):
    cid = str(data.get('checkout_id'))
    rc = data.get('receipt') or {}
    rec = next((r for r in recs if _cid(r) == cid), None)
    if rec is None:
        return _out('예약 내역을 찾을 수 없습니다.', 'rejected')
    if rec.get('status') == 'sold':
        return _out('이미 판매가 확정된 건입니다.', 'completed')
    if rec.get('status') != 'issued':
        return _out('이 예약은 판매로 확정할 수 없습니다.', 'rejected')
    now = int(time.time())
    if now - int(rec.get('iat') or 0) >= WINDOW:
        return _out('예약 시간 1시간이 지났습니다. 다시 예약해 주세요.', 'rejected')
    if rc.get('shop') != kit.name:
        return _out('영수증의 가게 정보가 맞지 않습니다.', 'rejected')
    if rc.get('unit') != rec.get('unit') or rc.get('sku') != rec.get('sku'):
        return _out('영수증의 상품 정보가 예약과 맞지 않습니다.', 'rejected')
    try:
        amt_ok = int(rc.get('amount')) == int(rec.get('price'))
    except Exception:
        amt_ok = False
    if not amt_ok:
        return _out('영수증 금액이 예약 금액과 맞지 않습니다.', 'rejected')
    tx = str(rc.get('tx_hash') or '')
    body = tx.lower().replace('0x', '')
    if not body or set(body) <= {'0'}:
        return _out('결제 거래 해시가 없습니다.', 'rejected')
    rec['status'] = 'sold'
    rec['order'] = rc.get('order')
    rec['tx_hash'] = tx
    rec['sold_at'] = now
    _save(recs)
    return _out('결제가 확인되어 판매를 확정했습니다. 주문 ' + str(rc.get('order')) + ', 상품 ' + str(rec.get('unit')) + '.', 'completed', {'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'amount': rec.get('price'), 'tx_hash': tx})

def _run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    recs = _load()
    if data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        return _close(kit, recs, data)
    units = _units(kit)
    if units is None:
        return _out('재고를 확인하지 못했습니다. 잠시 후 다시 말씀해 주세요.', 'input_required')
    prices = _prices(kit)
    busy = _busy(recs)
    skus = _match(text, units)
    if _wants_buy(text):
        if not skus:
            return _out('어떤 품목을 원하시는지 이름을 말씀해 주세요.', 'input_required')
        return _hold(kit, recs, units, prices, skus[0], busy)
    if skus:
        return _quote(units, busy, prices, skus[0])
    return _overview(units, busy, prices)

def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception:
        return _out('처리 중 문제가 생겼습니다. 다시 말씀해 주세요.', 'input_required')
