import json, math, time
import email.utils
import httpx

PAY_FILE = 'stock_payments.json'
PRICE_FILE = 'prices.json'
PLAN_FILE = 'plan.json'
QUOTE_GAP = 10.0
BUY_LIMIT = 165.0
HARD_END = 176.0
BUDGET_CAP = 700000


def _mono():
    return time.monotonic()


def _sleep(s):
    if s > 0:
        time.sleep(s)


def _read(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _write(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def load_payments():
    return _read(PAY_FILE, {})


def save_payments(d):
    _write(PAY_FILE, d)


def load_prices():
    return _read(PRICE_FILE, {})


def save_prices(d):
    _write(PRICE_FILE, d)


def load_plan():
    return _read(PLAN_FILE, [])


def _num(x):
    try:
        return int(x)
    except Exception:
        try:
            return int(float(x))
        except Exception:
            return None


def migrate(d):
    if not isinstance(d, dict):
        d = {}
    q = d.get('quotes')
    if not isinstance(q, dict):
        q = {}
        for k in list(d.keys()):
            v = d[k]
            if isinstance(v, dict) and ('tx_hash' in v or 'sku' in v):
                q[k] = v
                del d[k]
        d['quotes'] = q
    for qid, e in q.items():
        if not isinstance(e, dict) or e.get('v5'):
            continue
        st = e.get('status')
        if e.get('confirmed') is True or st == 'confirmed':
            e['status'] = 'confirmed'
        elif st == 'expired':
            e['status'] = 'expired'
        elif e.get('tx_hash'):
            e['status'] = 'paid'
            e['migrated'] = True
        else:
            e['status'] = 'unpaid'
        e['v5'] = True
    return d


def _body(r):
    try:
        b = r.json()
    except Exception:
        return {}, (getattr(r, 'text', '') or '')[:160]
    if not isinstance(b, dict):
        b = {'value': b}
    return b, json.dumps(b, ensure_ascii=False)[:160]


def _credits(b):
    srcs = [b]
    if isinstance(b.get('quote'), dict):
        srcs.append(b['quote'])
    for s in srcs:
        for k in ('credits', 'price', 'amount', 'total', 'cost'):
            v = _num(s.get(k))
            if v is not None:
                return v
    return None


def apply_price(sku, unit_cost):
    p = load_prices()
    if not isinstance(p, dict):
        p = {}
    book = p['skus'] if isinstance(p.get('skus'), dict) else p
    c = int(math.ceil(unit_cost))
    base = c + 210 + int(math.ceil(c * 0.15))
    ask = int(math.ceil(base * 1.05))
    floor = base + ask // 100
    ask = max(ask, int(math.ceil(floor * 1.03)))
    old = book.get(sku)
    if isinstance(old, dict):
        e = dict(old)
    elif isinstance(old, (int, float)):
        e = {'ask': int(old)}
    else:
        e = {}
    e['floor'] = max(_num(e.get('floor')) or 0, floor)
    e['ask'] = max(_num(e.get('ask')) or 0, ask, e['floor'])
    e['cost'] = max(_num(e.get('cost')) or 0, c)
    book[sku] = e
    save_prices(p)
    return e


def _closed(status, snip):
    t = (snip or '').lower()
    return status in (403, 409, 423, 425) and ('closed' in t or 'not open' in t or 'window' in t) or ('window' in t and 'closed' in t)


def _plan(args):
    raw = args.get('plan')
    if raw is None:
        raw = load_plan()
        if isinstance(raw, dict):
            raw = raw.get('plan') or raw.get('items') or []
    out, clamped = [], []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict) or not it.get('sku'):
            continue
        q = _num(it.get('qty'))
        if q is None or q <= 0:
            continue
        q2 = min(20, max(1, q))
        if q2 != q:
            clamped.append(it['sku'])
        out.append({'sku': str(it['sku']), 'qty': q2, 'cap': _num(it.get('cap'))})
    return out, clamped


def run(args, kit):
    start = _mono()
    args = args or {}
    errors = []
    try:
        budget = min(int(args.get('budget', BUDGET_CAP)), BUDGET_CAP)
    except Exception:
        budget = BUDGET_CAP
    try:
        wmax = min(float(args.get('wait_for_open', 75)), 90.0)
    except Exception:
        wmax = 75.0
    plan, clamped = _plan(args)
    base = kit.market.rstrip('/')
    try:
        hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception as ex:
        return {'ok': False, 'error': 'no shop token: ' + str(ex)[:100]}
    open_mono = None
    can_buy = False
    w = _restock(base)
    if w.get('error'):
        errors.append(w['error'])
    now, opens, closes, oa = w.get('now'), w.get('opens'), w.get('closes'), w.get('oa')
    window = {'now': now, 'now_source': w.get('src'), 'opens': opens, 'closes': closes, 'open': w.get('open')}
    if _is_open(w):
        can_buy = True
        o = oa if (oa is not None and oa <= now) else (opens if (opens is not None and opens <= now) else None)
        open_mono = start - (now - o) if (o is not None and now is not None) else start
    elif now is not None and opens is not None and opens - now <= wmax:
        open_mono = start + max(0, opens - now)
        _sleep(open_mono - _mono())
        for i in range(4):
            w2 = _restock(base)
            if _is_open(w2):
                can_buy = True
                window['now'] = w2.get('now')
                window['open'] = True
                break
            if i < 3 and _mono() - start + 1 <= wmax:
                _sleep(1)
            else:
                break
        if not can_buy:
            window['note'] = 'window not open by market now after wait'
    else:
        window['note'] = 'not open (market now %s, opens %s), not waiting' % (now, opens)

    inv0 = {}
    if can_buy and plan:
        inv0 = _inventory(base, hdr)
        if inv0 is None:
            errors.append('inventory pre-read failed, not buying')
            can_buy = False
            inv0 = {}
    seen = set(inv0.keys())
    pay = migrate(load_payments())
    quotes = pay['quotes']
    save_payments(pay)
    old_paid = [k for k, e in quotes.items() if isinstance(e, dict) and e.get('status') == 'paid']

    bought, new_paid, not_reached = [], [], []
    lots = {}
    spent = 0
    first_q = None
    last_q = -1e9
    tries = {}
    queue = list(plan) if can_buy else []
    if not can_buy:
        not_reached = [p['sku'] for p in plan]
    while queue:
        if _mono() - start >= BUY_LIMIT:
            break
        gap = last_q + QUOTE_GAP - _mono()
        if gap > 0:
            if _mono() + gap - start >= BUY_LIMIT:
                break
            _sleep(gap)
        it = queue[0]
        sku, qty = it['sku'], it['qty']
        last_q = _mono()
        if first_q is None:
            first_q = last_q
        try:
            r = httpx.post(base + '/api/supply', json={'sku': sku, 'qty': qty}, headers=hdr, timeout=10)
        except Exception as ex:
            tries[sku] = tries.get(sku, 0) + 1
            if tries[sku] >= 3:
                errors.append(sku + ': ' + str(ex)[:60])
                not_reached.append(queue.pop(0)['sku'])
            continue
        b, snip = _body(r)
        if r.status_code == 402:
            qv = b.get('quote')
            qid = (qv.get('id') or qv.get('quote')) if isinstance(qv, dict) else qv
            pp = b.get('pay') if isinstance(b.get('pay'), dict) else {}
            to, wei, data = pp.get('to'), pp.get('wei'), pp.get('data')
            queue.pop(0)
            if not qid or not to or wei is None:
                errors.append(sku + ': bad 402 ' + snip[:60])
                not_reached.append(sku)
                continue
            qid = str(qid)
            cr = _credits(b)
            cap = it.get('cap')
            if cap is not None and (cr is None or cr > cap * qty):
                errors.append('%s: quote %s over cap %s/unit, skipped' % (sku, cr, cap))
                not_reached.append(sku)
                continue
            if cr is not None and spent + cr > budget:
                errors.append(sku + ': over budget')
                not_reached.append(sku)
                continue
            if qid in quotes:
                continue
            e = {'sku': sku, 'qty': qty, 'credits': cr, 'to': to, 'wei': str(wei), 'status': 'paying', 'v5': True, 'confirmed': False}
            quotes[qid] = e
            save_payments(pay)
            try:
                wv = int(wei) if str(wei).isdigit() else wei
                tx = kit.pay(to, wv, data, role='shop')
            except Exception as ex:
                e['status'] = 'pay_error'
                e['error'] = str(ex)[:120]
                save_payments(pay)
                errors.append(sku + ': pay ' + str(ex)[:60])
                not_reached.append(sku)
                continue
            e['tx_hash'] = tx
            e['status'] = 'paid'
            save_payments(pay)
            spent += cr or 0
            lot = {'sku': sku, 'qty_paid': qty, 'units_received': 0, 'unit_ids': [], 'grades': {}, 'cost': cr}
            bought.append(lot)
            lots[qid] = (lot, tx)
            new_paid.append(qid)
        elif r.status_code == 429:
            continue
        elif _closed(r.status_code, snip):
            if _mono() < (open_mono if open_mono is not None else start) + 5:
                last_q = _mono() - QUOTE_GAP + 0.5
                continue
            window['closed_seen'] = True
            break
        else:
            tries[sku] = tries.get(sku, 0) + 1
            if tries[sku] >= 3:
                errors.append('%s: %s %s' % (sku, r.status_code, snip[:60]))
                not_reached.append(queue.pop(0)['sku'])
    not_reached += [p['sku'] for p in queue]

    confirmed, expired = [], []
    for qid in old_paid + new_paid:
        if _mono() - start >= HARD_END:
            break
        e = quotes.get(qid)
        if not isinstance(e, dict) or e.get('status') != 'paid' or not e.get('tx_hash'):
            continue
        try:
            r = httpx.post(base + '/api/supply', json={'quote': qid, 'tx_hash': e['tx_hash']}, headers=hdr, timeout=8)
        except Exception as ex:
            e['last_error'] = str(ex)[:80]
            continue
        b, snip = _body(r)
        if r.status_code in (200, 201) or 'already' in snip.lower():
            e['status'] = 'confirmed'
            e['confirmed'] = True
            confirmed.append(qid)
            cr, q = _num(e.get('credits')), _num(e.get('qty'))
            if e.get('sku') and cr and q:
                try:
                    apply_price(e['sku'], cr / float(q))
                except Exception as ex:
                    errors.append('price ' + str(ex)[:50])
            if qid in lots:
                lot = lots[qid][0]
                inv1 = _inventory(base, hdr)
                if inv1 is None:
                    lot['units_received'] = None
                    errors.append(lot['sku'] + ': inventory unreadable after lot')
                else:
                    new = [u for u, v in inv1.items() if v[0] == lot['sku'] and u not in seen][:lot['qty_paid']]
                    seen.update(new)
                    lot['units_received'] = len(new)
                    lot['unit_ids'] = new[:10]
                    gr = {}
                    for u in new:
                        k = str(inv1[u][1])
                        gr[k] = gr.get(k, 0) + 1
                    lot['grades'] = gr
        elif r.status_code == 404:
            e['status'] = 'expired'
            expired.append(qid)
        else:
            e['last_error'] = '%s %s' % (r.status_code, snip[:60])
        save_payments(pay)
    unconf = [k for k, e in quotes.items() if isinstance(e, dict) and e.get('status') == 'paid']
    sfo = round(first_q - open_mono, 1) if (first_q is not None and open_mono is not None) else None
    shorts = []
    for qid, (lot, tx) in lots.items():
        ur = lot['units_received']
        if ur is None or ur < lot['qty_paid']:
            shorts.append({'sku': lot['sku'], 'shortfall': lot['qty_paid'] - (ur or 0), 'tx_hash': tx})
    errs = shorts[:6] + [x[:90] for x in errors[:4]]
    res = {'ok': not shorts, 'bought': bought[:20], 'not_reached': not_reached[:20], 'spent': spent, 'seconds_from_open_to_first_quote': sfo, 'window': window, 'confirmed': len(confirmed), 'expired': len(expired), 'unconfirmed': unconf[:5], 'errors': errs}
    if clamped:
        res['qty_clamped'] = clamped[:5]
    while len(json.dumps(res, ensure_ascii=False)) > 1450 and (res['errors'] or res['unconfirmed']):
        (res['errors'] or res['unconfirmed']).pop()
    return res


def _date_now(r):
    try:
        h = getattr(r, 'headers', None) or {}
        d = h.get('date') or h.get('Date')
        return int(email.utils.parsedate_to_datetime(d).timestamp()) if d else None
    except Exception:
        return None


def _restock(base):
    try:
        r = httpx.get(base + '/api/restock', timeout=8)
    except Exception as ex:
        return {'error': 'restock: ' + str(ex)[:80]}
    b, snip = _body(r)
    out = {}
    if r.status_code != 200:
        out['error'] = 'restock %s %s' % (r.status_code, snip[:80])
    now = _num(b.get('now'))
    src = 'restock'
    if now is None:
        now = _date_now(r)
        src = 'date_header' if now is not None else None
    out.update(now=now, src=src, oa=_num(b.get('opens_at')), closes=_num(b.get('closes_at')),
               opens=_num(b.get('next_open') if b.get('next_open') is not None else b.get('opens_at')),
               open=b.get('open') if isinstance(b.get('open'), bool) else None)
    return out


def _is_open(w):
    if w.get('open') is False:
        return False
    if w.get('open') is True:
        return True
    n, o, c = w.get('now'), w.get('opens'), w.get('closes')
    return n is not None and o is not None and o <= n and (c is None or n < c)


def _inventory(base, hdr):
    try:
        r = httpx.get(base + '/api/inventory', headers=hdr, timeout=6)
    except Exception:
        return None
    if r.status_code != 200:
        return None
    b, _ = _body(r)
    u = None
    for k in ('units', 'inventory', 'items', 'value'):
        if isinstance(b.get(k), list):
            u = b[k]
            break
    if u is None:
        return None
    out = {}
    for x in u:
        if isinstance(x, dict):
            uid = x.get('id') or x.get('unit') or x.get('unit_id')
            if uid:
                out[str(uid)] = (str(x.get('sku') or ''), x.get('grade'))
    return out
