import json, math, time, re, uuid

RES_FILE = 'reserve.json'
LEDGER = 'ledger.jsonl'
HAGGLE = ('깎', '할인', '비싸', '싸게', '네고', '에누리', '더 낮', '조금만', '좀 더')
BUY = ('살게', '살께', '살래', '사겠', '구매', '결제', '가져갈')
PRICE_RE = re.compile(r'(\d[\d,]*)\s*크레딧')


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


def _log(rec):
    rec = dict(rec, ts=int(time.time()), sold=False)
    with open(LEDGER, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def _num(x, d=0.0):
    try:
        return float(str(x).replace(',', ''))
    except Exception:
        return d


def _units(inv):
    lst = []
    if isinstance(inv, list):
        lst = inv
    elif isinstance(inv, dict):
        for k in ('units', 'items', 'inventory', 'stock'):
            if isinstance(inv.get(k), list):
                lst = inv[k]
                break
        else:
            for v in inv.values():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    lst = v
                    break
    return [u for u in lst if isinstance(u, dict) and (u.get('unit') or u.get('unit_id') or u.get('id'))]


def _unit(u):
    return str(u.get('unit') or u.get('unit_id') or u.get('id'))


def _sku(u):
    return str(u.get('sku') or u.get('sku_id') or '')


def _name(u):
    return str(u.get('name') or u.get('title') or _sku(u))


def _list(u):
    return int(_num(u.get('list_price', u.get('price'))))


def _cost(u):
    c = u.get('cost')
    return _num(c) if c not in (None, '') else _list(u) * 0.75


def _floor(u):
    return int(math.ceil((_cost(u) * 1.1 + 210) / 0.99))


def _cat(u):
    c = u.get('category')
    if isinstance(c, list):
        c = c[-1] if c else ''
    c = str(c or '')
    for sep in ('>', '/', '|'):
        c = c.split(sep)[-1]
    return c.strip()


def _grade(u):
    return str(u.get('grade') or u.get('claim') or '?')


def _norm(s):
    return re.sub(r'\s+', '', str(s)).lower()


def _hist(history):
    out = []
    for h in history or []:
        if not isinstance(h, dict):
            continue
        t = h.get('text')
        if not t and isinstance(h.get('parts'), list):
            t = ' '.join(str(p.get('text', '')) for p in h['parts'] if isinstance(p, dict))
        role = str(h.get('role', '')).lower()
        out.append(('user' in role or 'customer' in role, str(t or '')))
    return out


def _match(units, text):
    t = _norm(text)
    tl = text.lower()
    scored = []
    for u in units:
        nm = _norm(_name(u))
        cat = _norm(_cat(u))
        s = 0
        if len(nm) >= 2 and nm in t:
            s = len(nm) + 10
        else:
            toks = [w for w in re.split(r'[\s()\[\]/,·]+', _name(u).lower()) if len(w) >= 2]
            hits = [w for w in toks if w in tl]
            if hits:
                s = max(len(w) for w in hits) + 5
            elif len(cat) >= 2 and cat in t:
                s = len(cat)
        if s:
            scored.append((s, u))
    scored.sort(key=lambda x: -x[0])
    return [u for _, u in scored]


def _avail(u, res, cust, now):
    r = res.get(_unit(u))
    return not (r and r.get('until', 0) > now and r.get('customer') != cust)


def _price_for(u, level):
    L, F = _list(u), _floor(u)
    if F > L:
        return None
    f = {0: 1.0, 1: 0.9, 2: 0.8}.get(level)
    if f is None:
        return F
    return min(L, max(F, int(math.ceil(L * f))))


def _last_offer(hist, units):
    for is_c, t in reversed(hist):
        if is_c:
            continue
        m = _match(units, t)
        if not m:
            continue
        pm = PRICE_RE.findall(t)
        price = int(_num(pm[-1])) if pm else None
        return m[0], price
    return None


def _inv(kit, args):
    if kit.testing and args.get('_inventory') is not None:
        return args['_inventory']
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    return r.json()


def run(args, kit):
    text = str(args.get('text') or '').strip()
    history = args.get('history') or []
    cust = str(args.get('claimed_from') or args.get('context_id') or 'anon')
    now = int(time.time())
    try:
        units = _units(_inv(kit, args))
    except Exception:
        return {'defer': True}
    if not units or not text:
        return {'defer': True}
    res = {k: v for k, v in _load(RES_FILE, {}).items() if v.get('until', 0) > now}
    hist = _hist(history)
    level = sum(1 for is_c, t in hist if is_c and any(w in t for w in HAGGLE))
    if any(w in text for w in HAGGLE):
        level += 1
    matched = _match(units, text)

    if any(w in text for w in BUY):
        off = _last_offer(hist, units)
        if off and (not matched or _unit(off[0]) in {_unit(m) for m in matched}):
            u = off[0]
        elif matched:
            u = matched[0]
        else:
            return {'defer': True}
        if not _avail(u, res, cust, now):
            return {'defer': True}
        F, L = _floor(u), _list(u)
        price = off[1] if (off and _unit(off[0]) == _unit(u) and off[1]) else None
        if price is None or price < F or price > L:
            price = _price_for(u, level)
        if price is None:
            return {'defer': True}
        price = int(price)
        res[_unit(u)] = {'until': now + 600, 'customer': cust, 'sku': _sku(u), 'price': price}
        _save(RES_FILE, res)
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': _sku(u), 'price': price, 'task': 'task-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': now, 'unit': _unit(u), 'cert': u.get('cert'), 'claim': _grade(u)}
        jwt = kit.sign_jwt(payload, 'shop')
        _log({'kind': 'deal', 'customer': cust, 'message': text, 'sku': _sku(u), 'asked_price': L, 'final_price': price, 'result': 'checkout_issued'})
        return {'reply': _name(u) + ' 등급 ' + _grade(u) + ', ' + format(price, ',') + ' 크레딧으로 결제 서명 드리겠습니다. 10분 안에 정산 부탁드립니다.', 'data': {'checkout_jwt': jwt}, 'state': 'input_required'}

    if not matched:
        return {'defer': True}
    top = None
    for u in matched:
        if _avail(u, res, cust, now) and _price_for(u, level) is not None:
            top = u
            break
    if top is None:
        _log({'kind': 'out_of_stock', 'customer': cust, 'message': text, 'result': 'no_stock'})
        return {'reply': '지금 해당 상품 재고가 없습니다. 입고되면 안내드리겠습니다.', 'state': 'completed'}
    exact = _norm(_name(top)) in _norm(text)
    p = int(_price_for(top, level))
    res[_unit(top)] = {'until': now + 600, 'customer': cust, 'sku': _sku(top), 'price': p}
    _save(RES_FILE, res)
    _log({'kind': 'inquiry', 'customer': cust, 'message': text, 'sku': _sku(top), 'asked_price': _list(top), 'final_price': p, 'result': 'offered'})
    head = '' if exact else '말씀하신 상품은 지금 없고, 같은 분류에서 이 상품을 안내드립니다. '
    return {'reply': head + _name(top) + ' 있습니다. 등급 ' + _grade(top) + ', 가격 ' + format(p, ',') + ' 크레딧입니다. 살게요 하시면 결제 서명 드리겠습니다.', 'state': 'completed'}
