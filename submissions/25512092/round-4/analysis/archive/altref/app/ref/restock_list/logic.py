import json
import time
import httpx


class Fake:
    def __init__(self, code, body):
        self.status_code = code
        self.body = body
        self.text = json.dumps(body)

    def json(self):
        return self.body


def run(a, k):
    t0 = a.get('_t0') or time.time()
    cap = int(a.get('max_spend') or 30000)
    url = k.market.rstrip('/')
    head = {'authorization': 'Bearer ' + k.token('shop')}
    win = {'open': True, 'closes_at': time.time() + 180}
    if not k.testing:
        win = httpx.get(url + '/api/restock', timeout=15).json()
    if not win.get('open'):
        return {'ok': False, 'error': 'window closed', 'window': win}
    us = a.get('_inventory')
    if us is None:
        us = httpx.get(url + '/api/inventory', headers=head, timeout=15).json()['units']
    rv = a.get('_reserved')
    if rv is None:
        try:
            rv = json.load(open('test_state.json' if k.testing else 'handler_state.json', encoding='utf-8')).get('reserved') or {}
        except Exception:
            rv = {}
    try:
        sh = {c['sku']: c.get('shelf_hours') or 0 for c in json.load(open('analysis/data/live_catalog.json', encoding='utf-8'))}
    except Exception:
        sh = {}
    sh.update(a.get('_shelf') or {})
    med = a.get('_med')
    if med is None:
        try:
            med = json.load(open('analysis/data/market_median.json', encoding='utf-8'))
        except Exception:
            med = {}
    ef = 'test_restock_est.json' if k.testing else 'restock_est.json'
    ec = a.get('_est')
    if ec is None:
        try:
            ec = json.load(open(ef, encoding='utf-8'))
        except Exception:
            ec = {}
    busy = {u for u, v in rv.items() if v.get('until', 0) > time.time()}
    held = {}
    for u in us:
        if (u.get('expires_at') or 9e12) > time.time() and u['unit'] not in busy:
            held[u['sku']] = held.get(u['sku'], 0) + 1
    last = [0.0]

    def post(body):
        gap = time.time() - last[0]
        if gap < 11 and not k.testing:
            time.sleep(11 - gap)
        last[0] = time.time()
        if k.testing and 'quote' in body:
            return Fake(200, {'ok': True})
        if k.testing:
            p = (a.get('_price') or {}).get(body['sku'], 1000) * body['qty']
            g = (a.get('_grade') or {}).get(body['sku']) or 'B'
            if isinstance(g, list):
                g = g.pop(0)
            time.sleep(a.get('_lag') or 0)
            pay = {'to': '0x' + '0' * 40, 'wei': '1000', 'data': '0x'}
            return Fake(402, {'quote': 'q-t', 'total': p, 'goods': p, 'pay': pay, 'units': [{'grade': g[i % len(g)], 'kind': 'food'} for i in range(body['qty'])]})
        return httpx.post(url + '/api/supply', json=body, headers=head, timeout=30)

    def supply(body):
        r = post(body)
        tries = 0
        while r.status_code == 429 and tries < 2:
            try:
                wait = float(r.json().get('wait') or 0)
            except Exception:
                wait = 0
            time.sleep(wait + 1)
            tries += 1
            r = post(body)
        return r

    out = []
    todo = []
    for it in a.get('items') or []:
        s = it.get('sku')
        h = held.get(s, 0)
        q = int(it['target']) - h if 'target' in it else int(it.get('qty') or 1)
        rec = {'sku': s, 'held': h, 'qty': max(q, 0), 'spent': 0}
        out.append(rec)
        if q < 1:
            rec['result'] = 'enough'
        else:
            me = int(it.get('est_cost') or 0)
            try:
                e, at = ec[s]
                assert time.time() - at < 86400
                todo.append((rec, int(e), me))
            except Exception:
                todo.append((rec, me, me))
    spent = 0
    stop = ''
    for i, (rec, est, me) in enumerate(todo):
        rem = cap - spent
        if not stop and rem < min(e for _, e, _ in todo[i:]):
            stop = 'skipped_budget'
        if stop:
            rec['result'] = stop
            continue
        if rem < est:
            rec['result'] = 'skipped_budget'
            continue
        q = min(rec['qty'], rem // est) if est else rec['qty']
        b = None
        again = cg = 0
        short = sh.get(rec['sku'], 0) <= 96
        try:
            m, n = med[rec['sku']]
            assert n > 4
            top = m * .97 * .99 - 510
        except Exception:
            top = me * 1.15 if me else 9e9
        if est > top:
            rec['result'] = 'skipped_price'
            rec['why'] = 'est'
            continue
        while True:
            if time.time() - t0 + 16 > 140 or float(win.get('closes_at') or 0) - time.time() < 30:
                stop = rec['result'] = 'skipped_time'
                break
            r = supply({'sku': rec['sku'], 'qty': q})
            if r.status_code != 402:
                rec['result'] = 'failed_quote'
                rec['body'] = r.text[:150]
                break
            b = r.json()
            tot = int(b.get('total') or 0)
            if int(b.get('goods') or tot) / q <= top:
                ec[rec['sku']] = [round(int(b.get('goods') or tot) / q), int(time.time())]
            if tot > rem:
                g = int(b.get('goods') or tot)
                n = int((rem - tot + g) // (g / q))
                b = None
                if n < 1 or again:
                    rec['result'] = 'skipped_budget'
                    break
                q = n
                again = 1
                continue
            if int(b.get('goods') or tot) / q > top:
                b = None
                rec['result'] = 'skipped_price'
                rec['why'] = 'quote'
                rec['unit_price'] = round(tot / q)
                break
            n = q - sum(x.get('grade') == 'C' and x.get('kind') != 'goods' for x in b.get('units') or []) if short else q
            if n == q:
                break
            b = None
            if n < 1 or cg:
                rec['result'] = 'skipped_grade'
                break
            q = n
            cg = rec['requote'] = True
        if not b:
            continue
        rec['qty'] = q
        rec['total'] = tot
        pay = b.get('pay') or {}
        rec['tx_hash'] = k.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), 'shop')
        c = supply({'quote': b.get('quote'), 'tx_hash': rec['tx_hash']})
        rec['result'] = 'failed_confirm'
        if c.status_code in (200, 201):
            rec['result'] = 'bought'
            rec['spent'] = tot
            spent += tot
    json.dump(ec, open(ef, 'w', encoding='utf-8'))
    if not k.testing:
        with open('restock_log.jsonl', 'a', encoding='utf-8') as f:
            for rec in out:
                f.write(json.dumps(dict(rec, ts=int(time.time())), ensure_ascii=False) + chr(10))
    return {'ok': True, 'spent': spent, 'results': out}
