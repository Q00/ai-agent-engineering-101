import json
import math
import time

import httpx

PAY_FILE = 'stock_payments.json'
PRICE_FILE = 'prices.json'
PLAN_FILE = 'plan.json'
CAP = 700000
QUOTE_GAP = 10.0
TIME_LIMIT = 150.0


def _mono():
    return time.monotonic()


def _sleep(s):
    if s and s > 0:
        time.sleep(s)


def _req(kit, method, path, body=None, token=None):
    headers = {}
    if token:
        headers['authorization'] = 'Bearer ' + token
    try:
        r = httpx.request(method, kit.market.rstrip('/') + path, json=body, headers=headers, timeout=20)
    except Exception as e:
        return 0, {'error': str(e)[:200]}
    try:
        j = r.json()
    except Exception:
        j = {'text': r.text[:300]}
    if not isinstance(j, dict):
        j = {'body': j}
    return r.status_code, j


def _pay(kit, to, wei, data):
    return kit.pay(to, int(wei), data or '0x', role='shop')


def _int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default


def _num(x):
    if x is None or isinstance(x, bool):
        return None
    try:
        return float(x)
    except Exception:
        return None


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def load_payments():
    d = _load(PAY_FILE, {})
    if isinstance(d, list):
        return {str(r.get('quote')): r for r in d if isinstance(r, dict) and r.get('quote')}
    if isinstance(d, dict):
        q = d.get('quotes') if isinstance(d.get('quotes'), dict) else d
        return {k: v for k, v in q.items() if isinstance(v, dict)}
    return {}


def save_payments(p):
    _save(PAY_FILE, {'quotes': p})


def load_prices():
    d = _load(PRICE_FILE, {})
    return d if isinstance(d, dict) else {}


def save_prices(d):
    _save(PRICE_FILE, d)


def load_plan():
    d = _load(PLAN_FILE, {})
    items = d.get('items') if isinstance(d, dict) else d
    return [i for i in (items or []) if isinstance(i, dict) and _int(i.get('qty')) > 0]


def floor_for(cost):
    c = int(math.ceil(cost))
    base = c + 210 + int(math.ceil(c * 0.15))
    ask = int(math.ceil(base * 1.03))
    return base + ask // 100


def apply_price(prices, sku, qty, credits):
    book = prices.get('prices')
    if not isinstance(book, dict):
        book = {}
        prices['prices'] = book
    old = book.get(sku) if isinstance(book.get(sku), dict) else {}
    oq = max(0, _int(old.get('qty')))
    oc = _num(old.get('unit_cost'))
    qty = max(1, int(qty))
    unit = float(credits) / qty
    if oc is not None and oq > 0:
        avg = (oc * oq + unit * qty) / (oq + qty)
    else:
        avg = unit
    mx = max(_num(old.get('max_cost')) or 0.0, oc or 0.0, unit)
    fl = max(_int(old.get('floor')), floor_for(mx))
    ask = max(_int(old.get('ask')), int(math.ceil(fl * 1.03)))
    entry = dict(old)
    entry.update({'unit_cost': int(math.ceil(avg)), 'max_cost': int(math.ceil(mx)), 'qty': oq + qty,
                  'floor': fl, 'ask': ask, 'last_lot_cost': int(math.ceil(unit))})
    book[sku] = entry
    pb = prices.get('price_book')
    if isinstance(pb, dict):
        pb[sku] = dict(entry)
    return entry


def _quote_info(b):
    q = b.get('quote')
    src = q if isinstance(q, dict) else b
    if isinstance(q, dict):
        qid = q.get('id') or q.get('quote') or q.get('quote_id')
    else:
        qid = q or b.get('quote_id') or b.get('id')
    pay = src.get('pay') if isinstance(src.get('pay'), dict) else (b.get('pay') if isinstance(b.get('pay'), dict) else {})
    price = None
    for k in ('total', 'price', 'amount', 'cost', 'credits'):
        v = _num(src.get(k))
        if v is None:
            v = _num(b.get(k))
        if v is not None:
            price = v
            break
    data = pay.get('data') or pay.get('data_hex') or '0x'
    return (str(qid) if qid else None), pay.get('to'), pay.get('wei'), data, price


def _credit_wei(kit, cache):
    if 'cw' not in cache:
        cw = None
        st, b = _req(kit, 'GET', '/api/chain')
        if st == 200:
            for src in (b, b.get('chain') if isinstance(b.get('chain'), dict) else {}):
                v = _num(src.get('credit_wei'))
                if v:
                    cw = v
                    break
        cache['cw'] = cw
    return cache['cw']


def _confirm(kit, tok, pays, prices, rec):
    err = None
    for attempt in range(3):
        st, b = _req(kit, 'POST', '/api/supply', {'quote': rec['quote'], 'tx_hash': rec['tx_hash']}, tok)
        txt = json.dumps(b, ensure_ascii=False).lower()
        if st in (200, 201) or st == 409 or (st and 'already' in txt):
            rec['confirmed'] = True
            if not rec.get('applied') and rec.get('sku'):
                apply_price(prices, rec['sku'], _int(rec.get('qty'), 1) or 1, _num(rec.get('credits')) or 0)
                save_prices(prices)
                rec['applied'] = True
            rec.pop('confirm_error', None)
            save_payments(pays)
            return True, None
        err = 'HTTP %s: %s' % (st, txt[:160])
        if attempt < 2:
            _sleep(1)
    rec['confirm_error'] = err
    save_payments(pays)
    return False, err


def run(args, kit):
    args = args or {}
    t0 = _mono()

    def used():
        return _mono() - t0

    try:
        tok = kit.token('shop')
    except Exception as e:
        return {'ok': False, 'error': 'no shop token: ' + str(e)[:120]}
    pays = load_payments()
    prices = load_prices()

    earlier = []
    for qid, rec in list(pays.items()):
        rec.setdefault('quote', qid)
        if rec.get('tx_hash') and not rec.get('confirmed'):
            ok, err = _confirm(kit, tok, pays, prices, rec)
            earlier.append({'quote': qid, 'sku': rec.get('sku'), 'status': 'confirmed' if ok else 'unconfirmed', 'error': err})
        elif rec.get('confirmed') and not rec.get('applied') and rec.get('sku'):
            apply_price(prices, rec['sku'], _int(rec.get('qty'), 1) or 1, _num(rec.get('credits')) or 0)
            save_prices(prices)
            rec['applied'] = True
            save_payments(pays)

    raw = args.get('plan')
    if not isinstance(raw, list):
        raw = load_plan()
    plan, clamped = [], []
    for it in raw:
        if not isinstance(it, dict):
            continue
        sku = str(it.get('sku') or '').strip()
        q = _int(it.get('qty'))
        if not sku or q <= 0:
            continue
        qq = min(20, max(1, q))
        if qq != q:
            clamped.append({'sku': sku, 'asked': q, 'qty': qq})
        plan.append((sku, qq))

    budget = min(CAP, _int(args.get('budget'), CAP) or CAP)
    wfo = args.get('wait_for_open')
    wfo = 75.0 if wfo is None else (_num(wfo) or 0.0)
    wfo = max(0.0, min(90.0, wfo))

    state = {'bought': [], 'not_reached': [], 'spent': 0, 'window': {}}

    def finish(extra):
        unconf = [{'quote': q, 'sku': r.get('sku'), 'qty': r.get('qty'), 'tx_hash': r.get('tx_hash'),
                   'error': r.get('confirm_error')}
                  for q, r in pays.items() if r.get('tx_hash') and not r.get('confirmed')]
        unknown = [{'quote': q, 'sku': r.get('sku'), 'error': r.get('error')}
                   for q, r in pays.items() if r.get('status') == 'pay_unknown' and not r.get('tx_hash')]
        out = {'ok': True, 'bought': state['bought'], 'not_reached': state['not_reached'], 'unconfirmed': unconf,
               'pay_unknown': unknown, 'spent': state['spent'], 'window': state['window'], 'qty_clamped': clamped,
               'earlier': earlier}
        out.update(extra)
        out['seconds_used'] = round(used(), 1)
        return out

    if not plan:
        return finish({'note': 'empty plan'})

    st, rs = _req(kit, 'GET', '/api/restock')
    if st != 200:
        return finish({'ok': False, 'error': 'restock HTTP %s: %s' % (st, str(rs)[:160])})
    now = _num(rs.get('now'))
    opens = _num(rs.get('opens_at'))
    if opens is None:
        opens = _num(rs.get('next_open'))
    closes = _num(rs.get('closes_at'))
    state['window'] = {'opens_at': opens, 'closes_at': closes}
    if now is None:
        return finish({'ok': False, 'error': 'restock has no now'})
    if not rs.get('open'):
        if opens is None:
            return finish({'ok': False, 'error': 'window closed and no opens_at'})
        delta = opens - now
        if delta > wfo:
            state['not_reached'] = [s for s, _ in plan]
            return finish({'ok': False, 'opens_in': int(math.ceil(delta)), 'reason': 'window not open yet'})
        _sleep(max(0.0, delta) + 1)
        st, rs = _req(kit, 'GET', '/api/restock')
        now2 = _num(rs.get('now')) if st == 200 else None
        if now2 is None or not rs.get('open'):
            state['not_reached'] = [s for s, _ in plan]
            return finish({'ok': False, 'error': 'window still closed after waiting', 'restock_status': st})
        now = now2
        closes = _num(rs.get('closes_at'))
        o2 = _num(rs.get('opens_at'))
        state['window'] = {'opens_at': o2 if o2 is not None else opens, 'closes_at': closes}

    m_ref, t_ref = now, _mono()

    def mnow():
        return m_ref + (_mono() - t_ref)

    cache = {}
    last_q = None
    closed = False
    for sku, qty in plan:
        if closed or used() > TIME_LIMIT:
            state['not_reached'].append(sku)
            continue
        entry = None
        tries = 0
        while True:
            if used() > TIME_LIMIT:
                break
            if last_q is not None:
                gap = QUOTE_GAP - (_mono() - last_q)
                if gap > 0:
                    _sleep(gap)
            if used() > TIME_LIMIT:
                break
            last_q = _mono()
            st, b = _req(kit, 'POST', '/api/supply', {'sku': sku, 'qty': qty}, tok)
            if st == 429:
                txt = json.dumps(b, ensure_ascii=False).lower()
                op = _num(b.get('opens_at'))
                if (op is not None and op > mnow()) or 'closed' in txt or (closes is not None and mnow() >= closes):
                    closed = True
                    break
                tries += 1
                if tries > 3:
                    entry = {'sku': sku, 'qty': qty, 'credits': 0, 'status': 'rate_limited'}
                    break
                w = _num(b.get('wait')) or QUOTE_GAP
                _sleep(min(max(0.0, w - (_mono() - last_q)), 20.0))
                continue
            if st != 402:
                entry = {'sku': sku, 'qty': qty, 'credits': 0, 'status': 'error',
                         'error': 'HTTP %s: %s' % (st, json.dumps(b, ensure_ascii=False)[:160])}
                break
            qid, to, wei, data, price = _quote_info(b)
            if not qid or not to or _num(wei) is None:
                entry = {'sku': sku, 'qty': qty, 'credits': 0, 'status': 'bad_quote', 'error': str(b)[:160]}
                break
            if qid in pays and (pays[qid].get('tx_hash') or pays[qid].get('status') in ('paying', 'pay_unknown')):
                entry = {'sku': sku, 'qty': qty, 'credits': 0, 'status': 'already_paid', 'quote': qid}
                break
            cw = _credit_wei(kit, cache)
            by_wei = (float(wei) / cw) if cw else 0.0
            credits = int(math.ceil(max(price or 0.0, by_wei)))
            if credits <= 0:
                entry = {'sku': sku, 'qty': qty, 'credits': 0, 'status': 'no_price', 'quote': qid}
                break
            if state['spent'] + credits > budget:
                entry = {'sku': sku, 'qty': qty, 'credits': credits, 'status': 'over_budget', 'quote': qid}
                break
            rec = {'quote': qid, 'sku': sku, 'qty': qty, 'credits': credits, 'tx_hash': None,
                   'status': 'paying', 'requested_at': mnow()}
            pays[qid] = rec
            save_payments(pays)
            try:
                tx = _pay(kit, to, wei, data)
            except Exception as e:
                tx = None
                rec['error'] = str(e)[:160]
            if not tx:
                rec['status'] = 'pay_unknown'
                save_payments(pays)
                entry = {'sku': sku, 'qty': qty, 'credits': credits, 'status': 'pay_unknown', 'quote': qid,
                         'error': rec.get('error')}
                break
            rec.update({'tx_hash': str(tx), 'paid_at': mnow(), 'status': 'paid'})
            save_payments(pays)
            state['spent'] += credits
            entry = {'sku': sku, 'qty': qty, 'credits': credits, 'status': 'paid', 'quote': qid}
            break
        if entry is None:
            state['not_reached'].append(sku)
        else:
            state['bought'].append(entry)

    for e in state['bought']:
        if e.get('status') == 'paid':
            rec = pays.get(e['quote'])
            ok, err = _confirm(kit, tok, pays, prices, rec)
            e['status'] = 'confirmed' if ok else 'paid_unconfirmed'
            if err:
                e['error'] = err
    return finish({'closed_seen': closed})
