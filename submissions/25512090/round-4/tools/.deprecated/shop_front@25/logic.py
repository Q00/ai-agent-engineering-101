import json, os, time, secrets
import httpx

CK = 'checkouts.json'
SHOP = 'jaehoonang'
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

def _sold(recs, data):
    cid = str(data.get('checkout_id') or '').strip()
    rc = data.get('receipt')
    rec = next((r for r in recs if _cid(r) == cid), None)
    if rec is None:
        return _out('예약번호를 찾을 수 없습니다.', 'rejected')
    if rec.get('status') != 'issued':
        return _out('이미 처리된 예약입니다.', 'rejected')
    if int(time.time()) - int(rec.get('iat') or 0) >= WINDOW:
        return _out('예약 시간이 지났습니다. 다시 예약해 주세요.', 'rejected')
    if not isinstance(rc, dict) or rc.get('shop') != SHOP:
        return _out('영수증이 이 가게의 것이 아닙니다.', 'rejected')
    if rc.get('unit') != rec.get('unit') or rc.get('sku') != rec.get('sku'):
        return _out('영수증의 단위나 품목이 예약과 다릅니다.', 'rejected')
    try:
        if int(rc.get('amount')) != int(rec.get('price')):
            return _out('영수증 금액이 예약 금액과 다릅니다.', 'rejected')
    except Exception:
        return _out('영수증 금액을 읽을 수 없습니다.', 'rejected')
    tx = str(rc.get('tx_hash') or '')
    if not tx.replace('0x', '').strip('0'):
        return _out('결제 거래 해시가 없습니다.', 'rejected')
    rec['status'] = 'sold'
    rec['order'] = rc.get('order')
    rec['tx_hash'] = tx
    _save(recs)
    reply = '결제 확인되었습니다. %s 판매 완료, 이 단위는 더 이상 판매하지 않습니다. 주문번호 %s.' % (rec.get('sku'), rc.get('order'))
    return _out(reply, 'completed', {'checkout_id': cid, 'unit': rec.get('unit'), 'sku': rec.get('sku'), 'amount': rec.get('price')})

def run(args, kit):
    text = str(args.get('text') or '').strip()
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    recs = _load()
    if data.get('checkout_id') and isinstance(data.get('receipt'), dict):
        return _sold(recs, data)
    if not text:
        return _out('무엇을 도와드릴까요? 품목 이름이나 재고 문의를 말씀해 주세요.', 'input_required')
    units = _units(kit)
    if units is None:
        return _out('지금 재고를 불러올 수 없습니다. 잠시 후 다시 문의해 주세요.', 'input_required')
    prices = _prices(kit) or {}
    busy = _busy(recs)
    if _wants_buy(text):
        m = _match(text, units)
        if not m:
            return _out('어떤 품목인지 정확히 말씀해 주세요. 재고 목록은 재고 알려주세요 라고 물어보시면 됩니다.', 'input_required')
        if len(set(m)) > 1:
            names = sorted(set(_name(units, k) for k in m))
            return _out('후보가 여러 개입니다: ' + ' / '.join(names) + '. 정확한 품목명을 말씀해 주세요.', 'input_required')
        return _hold(kit, recs, units, prices, m[0], busy)
    return _out(_overview(units, busy, prices), 'input_required')
