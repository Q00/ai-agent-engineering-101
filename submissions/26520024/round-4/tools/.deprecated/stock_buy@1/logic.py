import json
import math
import time
import httpx

CAP = 700000
PRICE_FILE = 'prices.json'
PAY_FILE = 'stock_payments.json'
QUOTE_LIFE = 120
PRICE_KEYS = ['total', 'price', 'amount', 'cost', 'credits']
COST_KEYS = ['unit_cost', 'cost', 'unit_price', 'price_per_unit']


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def _num(v):
    try:
        if isinstance(v, bool):
            return None
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            return float(v.replace(',', ''))
    except Exception:
        pass
    return None


def _find(obj, key, depth=0):
    if depth > 4:
        return None
    if isinstance(obj, dict):
        if obj.get(key) is not None:
            return obj[key]
        for v in obj.values():
            r = _find(v, key, depth + 1)
            if r is not None:
                return r
    return None


def floor_for(cost):
    need = int(cost) + int(math.ceil(cost * 0.15)) + 210
    y = need
    while y - y // 100 < need:
        y += 1
    while y > 1 and (y - 1) - (y - 1) // 100 >= need:
        y -= 1
    return y


def _price_credits(body):
    srcs = [body]
    if isinstance(body, dict):
        for k in ('quote', 'pay'):
            if isinstance(body.get(k), dict):
                srcs.append(body[k])
    for s in srcs:
        for k in PRICE_KEYS:
            n = _num(s.get(k)) if isinstance(s, dict) else None
            if n is not None and n > 0:
                return n
    return None


def apply_price(prices, sku, qty, unit_cost, list_price, now):
    unit_cost = int(math.ceil(unit_cost))
    old = prices.get(sku) if isinstance(prices.get(sku), dict) else {}
    oq = int(old.get('qty') or 0)
    oc = _num(old.get('unit_cost')) or 0
    omax = _num(old.get('max_cost')) or oc
    ofloor = int(_num(old.get('floor')) or 0)
    tq = oq + qty
    wavg = int(math.ceil((oc * oq + unit_cost * qty) / float(tq))) if tq > 0 else unit_cost
    mx = int(max(omax, unit_cost))
    floor = max(ofloor, floor_for(mx))
    lp = list_price or _num(old.get('list'))
    ask = int(round(lp * 0.9)) if lp else int(round(unit_cost * 1.3))
    ask = max(ask, floor)
    e = {'unit_cost': wavg, 'max_cost': mx, 'qty': tq, 'floor': floor, 'ask': ask, 'updated': now}
    if lp:
        e['list'] = lp
    prices[sku] = e
    return e


def _qid(q):
    if isinstance(q, dict):
        return str(q.get('id') or q.get('quote') or json.dumps(q, sort_keys=True))
    return str(q)


def _confirm(base, hdr, rec):
    try:
        r = httpx.post(base + '/api/supply', json={'quote': rec['quote'], 'tx_hash': rec['tx_hash']}, headers=hdr, timeout=20)
    except Exception as e:
        return False, None, 'confirm error: ' + str(e)[:150]
    try:
        b = r.json()
    except Exception:
        b = {}
    if r.status_code == 200 and isinstance(b, dict) and not b.get('pending'):
        return True, b, None
    return False, b, 'confirm status ' + str(r.status_code)


def _record_confirm(rec, body, prices, now):
    qty = int(rec.get('qty') or 1)
    uc = None
    if isinstance(body, dict):
        for k in COST_KEYS:
            n = _num(_find(body, k))
            if n and n > 0:
                uc = n
                break
        if uc is None:
            t = _num(_find(body, 'total'))
            if t and t > 0:
                uc = t / qty
    if uc is None and rec.get('credits'):
        uc = float(rec['credits']) / qty
    lp = _num(_find(body, 'list_price')) if isinstance(body, dict) else None
    rec['status'] = 'confirmed'
    if uc is None:
        rec['note'] = 'no unit cost in confirm response; prices.json not updated'
        return None
    rec['unit_cost'] = uc
    if not rec.get('applied'):
        e = apply_price(prices, rec['sku'], qty, uc, lp, now)
        rec['applied'] = True
        return e
    return prices.get(rec['sku'])


def _run(args, kit):
    plan = args.get('plan') or []
    if not isinstance(plan, list):
        return {'ok': False, 'error': 'plan must be a list'}
    items = []
    for p in plan:
        try:
            q = int(p.get('qty'))
            s = str(p.get('sku') or '').strip()
        except Exception:
            return {'ok': False, 'error': 'bad plan item: ' + str(p)[:80]}
        if not s or q < 1 or q > 20:
            return {'ok': False, 'error': 'each item needs sku and qty 1-20: ' + str(p)[:80]}
        items.append((s, q))
    base = str(kit.market).rstrip('/')
    hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    t0 = time.monotonic()
    try:
        r = httpx.get(base + '/api/restock', timeout=10)
        rb = r.json()
        if r.status_code != 200:
            return {'ok': False, 'error': 'restock status ' + str(r.status_code)}
    except Exception as e:
        return {'ok': False, 'error': 'restock unreadable: ' + str(e)[:150]}
    now0 = _num(_find(rb, 'now'))
    closes = _num(_find(rb, 'closes_at'))
    is_open = _find(rb, 'open')
    if now0 is None:
        return {'ok': False, 'error': 'restock has no now'}

    def mnow():
        return now0 + (time.monotonic() - t0)

    payments = _load(PAY_FILE, {})
    if not isinstance(payments, dict):
        payments = {}
    prices = _load(PRICE_FILE, {})
    if not isinstance(prices, dict):
        prices = {}
    retried = []
    for qid, rec in list(payments.items()):
        if not isinstance(rec, dict) or rec.get('status') != 'paid' or not rec.get('tx_hash'):
            continue
        if mnow() > (_num(rec.get('expires_at')) or 0):
            rec['status'] = 'expired_unconfirmed'
            retried.append({'quote': qid, 'status': rec['status']})
            continue
        ok, body, err = _confirm(base, hdr, rec)
        if ok:
            _record_confirm(rec, body, prices, int(mnow()))
        else:
            rec['last_error'] = err
        retried.append({'quote': qid, 'sku': rec.get('sku'), 'status': rec['status'], 'error': err})
    if retried:
        _save(PAY_FILE, payments)
        _save(PRICE_FILE, prices)
    if not items:
        return {'ok': True, 'results': [], 'spent': 0, 'cap': CAP, 'retried': retried}
    if not is_open or closes is None or closes - now0 < 60:
        return {'ok': False, 'reason': 'window closed', 'restock': {'now': now0, 'closes_at': closes, 'open': is_open}, 'retried': retried}

    chain = {'wei': None, 'done': False}

    def credit_wei():
        if not chain['done']:
            chain['done'] = True
            try:
                cr = httpx.get(base + '/api/chain', timeout=10)
                chain['wei'] = _num(_find(cr.json(), 'credit_wei')) if cr.status_code == 200 else None
            except Exception:
                chain['wei'] = None
        return chain['wei']

    results = []
    spent = 0
    first = True
    for sku, qty in items:
        res = {'sku': sku, 'qty': qty}
        results.append(res)
        if time.monotonic() - t0 > 140:
            res.update(status='skipped', reason='call time budget used')
            continue
        if closes - mnow() < 20:
            res.update(status='skipped', reason='window closing')
            continue
        if not first and not getattr(kit, 'testing', False):
            time.sleep(10)
        first = False
        try:
            r = httpx.post(base + '/api/supply', json={'sku': sku, 'qty': qty}, headers=hdr, timeout=20)
            body = r.json()
        except Exception as e:
            res.update(status='error', error='quote failed: ' + str(e)[:150])
            continue
        if r.status_code != 402 or not isinstance(body, dict):
            res.update(status='error', error='quote status ' + str(r.status_code), body=str(body)[:200])
            continue
        quote = body.get('quote')
        pay = body.get('pay')
        if quote is None or not isinstance(pay, dict) or not pay.get('to') or pay.get('wei') is None:
            res.update(status='error', error='402 body lacks quote or pay', body=str(body)[:200])
            continue
        qid = _qid(quote)
        res['quote'] = qid
        old = payments.get(qid)
        if isinstance(old, dict) and old.get('tx_hash'):
            res.update(status=old.get('status'), reason='quote already paid; not paying again', tx_hash=old['tx_hash'])
            continue
        wei = _num(pay.get('wei'))
        if wei is None or wei < 0:
            res.update(status='error', error='bad wei')
            continue
        credits = _price_credits(body)
        cw = credit_wei()
        wc = int(math.ceil(wei / cw)) if cw and cw > 0 else None
        known = [c for c in (credits, wc) if c is not None]
        if not known:
            res.update(status='skipped', reason='no price and no convertible wei; refusing to pay')
            continue
        cost = int(math.ceil(max(known)))
        res['credits'] = cost
        if spent + cost > CAP:
            res.update(status='skipped', reason='cap ' + str(CAP) + ' would be exceeded', spent=spent)
            continue
        rec = {'sku': sku, 'qty': qty, 'quote': quote, 'credits': cost, 'status': 'paying', 'tx_hash': None,
               'expires_at': int(mnow() + QUOTE_LIFE), 'pay': {'to': pay.get('to'), 'wei': pay.get('wei')}}
        payments[qid] = rec
        _save(PAY_FILE, payments)
        try:
            data = pay.get('data')
            tx = kit.pay(pay['to'], int(wei), data if data is not None else '0x', role='shop')
        except Exception as e:
            rec['status'] = 'pay_unknown'
            rec['error'] = str(e)[:200]
            _save(PAY_FILE, payments)
            spent += cost
            res.update(status='pay_unknown', error=rec['error'], reason='payment may have been sent; check chain, not retried')
            continue
        spent += cost
        rec['tx_hash'] = tx
        rec['status'] = 'paid'
        _save(PAY_FILE, payments)
        res['tx_hash'] = tx
        ok, cb, err = _confirm(base, hdr, rec)
        if ok:
            e = _record_confirm(rec, cb, prices, int(mnow()))
            _save(PRICE_FILE, prices)
            res.update(status='confirmed', price_book=e)
        else:
            rec['last_error'] = err
            res.update(status='pending', error=err)
        _save(PAY_FILE, payments)
    return {'ok': True, 'results': results, 'spent': spent, 'cap': CAP, 'retried': retried}


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        return {'ok': False, 'error': 'stock_buy failed: ' + str(e)[:200]}
