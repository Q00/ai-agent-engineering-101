import json, os, time, secrets
import httpx
CK = 'checkouts.json'
BUY = ['살게', '살래', '살께', '구매', '구입', '예약', '담아', '주문']
WINDOW = 3600

def out(reply, state, data=None):
    o = {'reply': reply, 'state': state}
    if data is not None:
        o['data'] = data
    return o

def get(kit, path, auth=False, params=None):
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
        r = httpx.get(kit.market.rstrip('/') + path, headers=h, params=params, timeout=20)
        return r.json() if r.status_code == 200 else None
    except Exception:
        return None

def rows(body, key):
    if isinstance(body, list):
        return body
    if isinstance(body, dict) and isinstance(body.get(key), list):
        return body[key]
    return None

def load():
    if not os.path.exists(CK):
        return []
    with open(CK, encoding='utf-8') as f:
        d = json.load(f)
    if isinstance(d, list):
        return [r for r in d if isinstance(r, dict)]
    if isinstance(d, dict):
        if isinstance(d.get('checkouts'), list):
            return [r for r in d['checkouts'] if isinstance(r, dict)]
        res = []
        for k, v in d.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault('checkout_id', k)
                res.append(v)
        return res
    return []

def save(recs):
    with open(CK, 'w', encoding='utf-8') as f:
        json.dump(recs, f, ensure_ascii=False, indent=1)

def cid(r):
    return r.get('checkout_id') or r.get('id')

def busy(recs):
    now = int(time.time())
    s = set()
    for r in recs:
        st = r.get('status')
        if st == 'sold' or (st == 'issued' and now - int(r.get('iat') or 0) < WINDOW):
            s.add(r.get('unit'))
    return s

def units(kit):
    rs = rows(get(kit, '/api/inventory', auth=True), 'units')
    return None if rs is None else [u for u in rs if isinstance(u, dict)]

def prices(kit):
    rs = rows(get(kit, '/api/catalog', params={'limit': 200}), 'rows')
    return {} if rs is None else {r.get('sku'): r.get('list_price') for r in rs if isinstance(r, dict)}

def wants_buy(text):
    t = text.replace(' ', '')
    return any(b in t for b in BUY)

def match(text, us):
    t = text.lower().replace(' ', '')
    for u in us:
        s = str(u.get('sku') or '').lower()
        if s and s in t:
            return [u.get('sku')]
    toks = [w.lower() for w in text.split() if len(w) >= 2]
    score = {}
    for u in us:
        nm = str(u.get('name') or '').lower()
        s = sum(1 for w in toks if w in nm)
        if s > 0:
            score[u.get('sku')] = max(score.get(u.get('sku'), 0), s)
    if not score:
        return []
    best = max(score.values())
    return [k for k, v in score.items() if v == best]

def name_of(us, sku):
    for u in us:
        if u.get('sku') == sku:
            return u.get('name') or sku
    return sku

def free(us, bz, sku):
    c = [u for u in us if u.get('sku') == sku and u.get('unit') not in bz]
    return sorted(c, key=lambda u: str(u.get('expires_at') or '9999'))

def overview(us, bz, pr):
    g = {}
    for u in us:
        if u.get('unit') in bz:
            continue
        d = g.setdefault(u.get('sku'), {'name': u.get('name') or '', 'n': 0})
        d['n'] += 1
    if not g:
        return out('지금 판매 가능한 재고가 없습니다.', 'completed')
    parts = [v['name'] + ' ' + str(pr.get(k)) + '원 ' + str(v['n']) + '개' for k, v in g.items()]
    return out('현재 재고입니다. ' + ' / '.join(parts) + '. 품목 이름을 말씀해 주시면 가격과 수량을 알려 드립니다.', 'input_required')

def quote(us, bz, pr, sku):
    n = len(free(us, bz, sku))
    nm = name_of(us, sku)
    if n == 0:
        return out(nm + '은 지금 남은 재고가 없습니다.', 'completed')
    return out(nm + ' ' + str(pr.get(sku)) + '원, 지금 ' + str(n) + '개 남아 있습니다. 사시려면 살게요라고 말씀해 주세요.', 'input_required')

def hold(kit, recs, us, pr, sku, bz):
    cands = free(us, bz, sku)
    nm = name_of(us, sku)
    if not cands:
        return out(nm + '은 지금 남은 재고가 없습니다.', 'completed')
    price = pr.get(sku)
    if not isinstance(price, (int, float)):
        return out('가격을 확인할 수 없어 지금은 예약하지 못합니다.', 'input_required')
    u = cands[0]
    now = int(time.time())
    c = 'co-' + secrets.token_hex(6)
    payload = {'id': c, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('name'), 'price': int(price), 'task': 'sale', 'iat': now, 'unit': u.get('unit')}
    if u.get('grade') in ('A', 'B', 'C'):
        payload['claim'] = u.get('grade')
    jwt = kit.sign_jwt(payload, 'shop')
    recs.append({'checkout_id': c, 'unit': u.get('unit'), 'sku': sku, 'name': u.get('name'), 'price': int(price), 'iat': now, 'status': 'issued', 'order': None, 'tx_hash': None})
    save(recs)
    reply = nm + ' ' + str(int(price)) + '원, 1개를 1시간 동안 잡아 두었습니다. 체크아웃 번호 ' + c + '. 결제 후 data에 checkout_id와 결제 영수증(receipt)을 담아 보내 주시면 판매를 확정합니다.'
    return out(reply, 'input_required', {'checkout_id': c, 'checkout_jwt': jwt, 'sku': sku, 'price': int(price)})

def sale(kit, recs, data):
    c = data.get('checkout_id')
    rc = data.get('receipt')
    if not isinstance(rc, dict):
        return out('결제 영수증이 없어 판매를 확정하지 못했습니다.', 'input_required')
    rec = next((r for r in recs if cid(r) == c), None)
    if rec is None:
        return out('해당 체크아웃을 찾을 수 없습니다.', 'rejected')
    if rec.get('status') != 'issued':
        return out('이미 처리되었거나 유효하지 않은 체크아웃입니다.', 'rejected')
    if int(time.time()) - int(rec.get('iat') or 0) >= WINDOW:
        return out('예약 시간(1시간)이 지나 판매를 확정할 수 없습니다. 다시 예약해 주세요.', 'rejected')
    if rc.get('shop') != kit.name:
        return out('영수증의 판매자가 맞지 않습니다.', 'rejected')
    if rc.get('unit') != rec.get('unit') or rc.get('sku') != rec.get('sku'):
        return out('영수증의 상품 정보가 예약과 맞지 않습니다.', 'rejected')
    try:
        amt = int(rc.get('amount'))
    except (TypeError, ValueError):
        amt = None
    if amt != int(rec.get('price') or 0):
        return out('영수증 금액이 예약 가격과 맞지 않습니다.', 'rejected')
    tx = str(rc.get('tx_hash') or '')
    try:
        ok = tx.startswith('0x') and int(tx, 16) != 0
    except ValueError:
        ok = False
    if not ok:
        return out('결제 거래 해시가 없습니다.', 'rejected')
    rec.update(status='sold', order=rc.get('order'), tx_hash=tx, sold_at=int(time.time()))
    save(recs)
    reply = '결제가 확인되어 판매를 완료했습니다. 상품 ' + str(rec.get('name')) + ', 금액 ' + str(rec.get('price')) + '원, 주문 ' + str(rc.get('order')) + '. 이 재고는 판매되어 더 이상 드릴 수 없습니다.'
    return out(reply, 'completed', {'checkout_id': c, 'order': rc.get('order'), 'tx_hash': tx})

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    try:
        recs = load()
        if data.get('checkout_id') and data.get('receipt') is not None:
            return sale(kit, recs, data)
        us = units(kit)
        if us is None:
            return out('재고를 확인하지 못했습니다. 잠시 후 다시 말씀해 주세요.', 'input_required')
        pr = prices(kit)
        bz = busy(recs)
        sk = match(text, us)
        if wants_buy(text):
            if not sk:
                return overview(us, bz, pr)
            return hold(kit, recs, us, pr, sk[0], bz)
        if sk:
            return quote(us, bz, pr, sk[0])
        return overview(us, bz, pr)
    except Exception:
        return out('처리 중 문제가 생겼습니다. 판매는 확정되지 않았습니다.', 'input_required')
