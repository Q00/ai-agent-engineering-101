import httpx, json, os, time, secrets

CK = 'checkouts.json'
BUY = ['살게', '살래', '살께', '구매', '구입', '담아', '사고 싶', '사고싶', '사겠', '예약해', '예약할', '주문']
INQ = ['재고', '가격', '얼마', '알려', '있나요', '있어요', '있는지', '있습니까']
WINDOW = 3600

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
        return 'list', []
    with open(CK, encoding='utf-8') as f:
        d = json.load(f)
    if isinstance(d, list):
        return 'list', d
    if isinstance(d, dict) and isinstance(d.get('checkouts'), list):
        return 'wrap', d['checkouts']
    recs = []
    if isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                recs.append(v)
    return 'map', recs

def _save(shape, recs):
    if shape == 'wrap':
        out = {'checkouts': recs}
    elif shape == 'map':
        out = {r['checkout_id']: r for r in recs if r.get('checkout_id')}
    else:
        out = recs
    with open(CK, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

def _busy(recs):
    now = int(time.time())
    s = set()
    for r in recs:
        if not isinstance(r, dict):
            continue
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
    body = _get(kit, '/api/catalog')
    rows = _rows(body, 'rows') if body is not None else None
    if rows is None:
        return None
    return {r.get('sku'): r.get('list_price') for r in rows if isinstance(r, dict)}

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
            return u.get('name') or ''
    return ''

def _free(units, busy, sku):
    return [u for u in units if u.get('sku') == sku and u.get('unit') not in busy]

def _wants_buy(text):
    t = text.replace(' ', '')
    if any(b.replace(' ', '') in t for b in BUY):
        return True
    inq = any(q in text for q in INQ)
    return ('주세요' in text) and not inq

def _lines(units, busy, prices):
    g = {}
    for u in units:
        if u.get('unit') in busy:
            continue
        d = g.setdefault(u.get('sku'), {'name': u.get('name') or '', 'n': 0})
        d['n'] += 1
    if not g:
        return '지금 판매 가능한 재고가 없습니다.'
    rows = ['%s %s원 %d개' % (v['name'], prices.get(k), v['n']) for k, v in g.items()]
    return '현재 재고입니다. ' + ' / '.join(rows) + '. 품목을 말씀해 주시면 가격과 수량을 알려 드립니다.'

def _quote(units, busy, prices, sku):
    n = len(_free(units, busy, sku))
    if n == 0:
        return '%s은 지금 남은 재고가 없습니다.' % _name(units, sku)
    return '%s 1개 %s원, 현재 %d개 남아 있습니다. 사시려면 살게요라고 말씀해 주세요.' % (_name(units, sku), prices.get(sku), n)

def _issue(kit, shape, recs, units, prices, sku, busy):
    cands = _free(units, busy, sku)
    if not cands:
        return _out('지금 판매 가능한 재고가 없습니다.', 'completed')
    cands.sort(key=lambda u: str(u.get('expires_at') or '9999'))
    u = cands[0]
    price = prices.get(sku)
    if not isinstance(price, (int, float)):
        return _out('가격을 확인할 수 없어 지금은 예약하지 못합니다.', 'input_required')
    now = int(time.time())
    cid = 'co-' + secrets.token_hex(6)
    payload = {'id': cid, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('name'), 'price': int(price), 'task': 'sale', 'iat': now, 'unit': u.get('unit')}
    if u.get('grade') in ('A', 'B', 'C'):
        payload['claim'] = {'grade': u.get('grade')}
    jwt = kit.sign_jwt(payload, 'shop')
    recs.append({'checkout_id': cid, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'iat': now, 'status': 'issued'})
    _save(shape, recs)
    reply = '%s 1개를 %d원에 1시간 예약해 드렸습니다. 예약번호 %s. 입금 후 영수증을 data.checkout_id와 data.receipt로 보내 주시면 판매를 확정하겠습니다.' % (u.get('name') or '', int(price), cid)
    return _out(reply, 'input_required', {'checkout_id': cid, 'checkout_jwt': jwt, 'price': int(price), 'unit': u.get('unit'), 'sku': sku})

def _same(a, b):
    try:
        return int(a) == int(b)
    except Exception:
        return False

def _verify(name, shape, recs, data):
    cid = str(data.get('checkout_id'))
    rc = data.get('receipt')
    rec = None
    for r in recs:
        if isinstance(r, dict) and r.get('checkout_id') == cid:
            rec = r
    if rec is None or rec.get('status') != 'issued' or not isinstance(rc, dict):
        return _out('예약 내역을 확인할 수 없어 판매로 처리하지 않습니다.', 'rejected')
    tx = str(rc.get('tx_hash') or '')
    ok = (rc.get('shop') == name and rc.get('unit') == rec.get('unit') and rc.get('sku') == rec.get('sku')
          and _same(rc.get('amount'), rec.get('price')) and tx.lower().strip('0x') != '' and tx.startswith('0x'))
    if not ok:
        return _out('영수증 내용이 예약과 맞지 않아 판매로 처리하지 않습니다.', 'rejected')
    rec['status'] = 'sold'
    rec['order'] = rc.get('order')
    rec['tx_hash'] = tx
    _save(shape, recs)
    return _out('판매가 확정되었습니다. %s 1개, 예약번호 %s. 이 단위는 더 이상 판매 목록에 없습니다.' % (rec.get('name') or '', cid), 'completed', {'checkout_id': cid, 'sold': True})

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    shape, recs = _load()
    if data.get('checkout_id') and data.get('receipt') is not None:
        return _verify(kit.name, shape, recs, data)
    units = _units(kit)
    prices = _prices(kit)
    if units is None or prices is None:
        return _out('지금은 재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.', 'input_required')
    busy = _busy(recs)
    matches = _match(text, units)
    if not matches:
        return _out(_lines(units, busy, prices), 'input_required')
    if len(matches) > 1:
        names = ' / '.join('%s %s원' % (_name(units, s), prices.get(s)) for s in matches)
        return _out('해당 품목이 여러 개입니다: ' + names + '. 어느 것을 원하시는지 말씀해 주세요.', 'input_required')
    sku = matches[0]
    if _wants_buy(text):
        return _issue(kit, shape, recs, units, prices, sku, busy)
    return _out(_quote(units, busy, prices, sku), 'input_required')
