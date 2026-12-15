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
        for k in (key, 'result', 'data'):
            v = body.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict) and isinstance(v.get(key), list):
                return v[key]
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
        json.dump(recs, f, ensure_ascii=False)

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
    body = _get(kit, '/api/inventory', auth=True)
    rows = _rows(body, 'units') if body is not None else None
    if rows is None:
        return None
    return [u for u in rows if isinstance(u, dict)]

def _prices(kit):
    body = _get(kit, '/api/catalog', params={'limit': 200})
    rows = _rows(body, 'rows') if body is not None else None
    if rows is None:
        return None
    return {r.get('sku'): r.get('list_price') for r in rows if isinstance(r, dict)}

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
        return '지금 판매 가능한 재고가 없습니다.'
    rows = ['%s %s원 %d개' % (v['name'], prices.get(k), v['n']) for k, v in g.items()]
    return '현재 재고입니다. ' + ' / '.join(rows) + '. 품목 이름을 말씀해 주시면 가격과 수량을 알려 드립니다.'

def _hold(kit, recs, units, prices, sku, busy):
    cands = _free(units, busy, sku)
    if not cands:
        return _out('%s은 지금 남은 재고가 없습니다.' % _name(units, sku), 'completed')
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
    recs.append({'id': cid, 'checkout_id': cid, 'unit': u.get('unit'), 'sku': sku, 'price': int(price), 'task': 'sale', 'iat': now, 'status': 'issued', 'checkout_jwt': jwt})
    _save(recs)
    reply = '%s 1개 %d원을 1시간 예약했습니다. 결제하신 뒤 영수증을 보내 주시면 판매로 확정합니다. 예약번호 %s.' % (u.get('name') or sku, int(price), cid)
    return _out(reply, 'input_required', {'checkout_id': cid, 'checkout_jwt': jwt, 'unit': u.get('unit'), 'sku': sku, 'price': int(price)})

def _sell(recs, data):
    cid = data.get('checkout_id')
    rc = data.get('receipt')
    if not cid or not isinstance(rc, dict):
        return _out('예약번호와 영수증이 필요합니다.', 'input_required')
    rec = None
    for r in recs:
        if _cid(r) == cid:
            rec = r
            break
    if rec is None or rec.get('status') != 'issued':
        return _out('확정할 수 있는 예약이 없습니다.', 'rejected')
    if int(time.time()) - int(rec.get('iat') or 0) >= WINDOW:
        return _out('예약 시간이 지나 확정할 수 없습니다.', 'rejected')
    ok = (rc.get('shop') == rec.get('shop', rc.get('shop')) or rc.get('shop') == 'jaehoonang') and rc.get('unit') == rec.get('unit') and rc.get('sku') == rec.get('sku') and rc.get('amount') == rec.get('price') and bool(rc.get('tx_hash')) and rc.get('tx_hash') != '0x' + '0' * 64
    if not ok:
        return _out('영수증이 예약 내용과 맞지 않아 판매로 확정하지 못했습니다.', 'rejected')
    rec['status'] = 'sold'
    rec['order'] = rc.get('order')
    rec['tx_hash'] = rc.get('tx_hash')
    _save(recs)
    return _out('판매가 확정되었습니다. 감사합니다. 예약번호 %s.' % cid, 'completed', {'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'order': rec.get('order'), 'tx_hash': rec.get('tx_hash')})

def run(args, kit):
    text = str((args or {}).get('text') or '')
    data = (args or {}).get('data') or {}
    recs = _load()
    if isinstance(data, dict) and data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        return _sell(recs, data)
    units = _units(kit)
    prices = _prices(kit)
    if units is None or prices is None:
        return _out('지금 재고나 가격을 불러오지 못했습니다. 잠시 후 다시 말씀해 주세요.', 'input_required')
    busy = _busy(recs)
    if _wants_buy(text):
        hits = _match(text, units)
        if len(hits) == 1:
            return _hold(kit, recs, units, prices, hits[0], busy)
        if not hits:
            return _out('어떤 품목을 원하시는지 이름을 알려 주세요.', 'input_required')
        return _out('여러 품목이 해당합니다. 정확한 이름이나 용량을 알려 주세요.', 'input_required')
    return _out(_overview(units, busy, prices), 'input_required')
