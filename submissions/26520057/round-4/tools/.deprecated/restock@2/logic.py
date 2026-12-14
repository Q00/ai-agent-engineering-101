import httpx, time

def _pairs(obj, keys):
    out = {}
    if isinstance(obj, dict):
        for k in ('prices', 'items', 'data', 'demand', 'supply_prices', 'skus'):
            if k in obj and isinstance(obj[k], (list, dict)):
                return _pairs(obj[k], keys)
        for k, v in obj.items():
            if isinstance(v, (int, float)):
                out[k] = v
            elif isinstance(v, dict):
                for kk in keys:
                    if isinstance(v.get(kk), (int, float)):
                        out[k] = v[kk]
                        break
    elif isinstance(obj, list):
        for e in obj:
            if isinstance(e, dict) and 'sku' in e:
                for kk in keys:
                    if isinstance(e.get(kk), (int, float)):
                        out[e['sku']] = e[kk]
                        break
    return out

def run(args, kit):
    max_items = args.get('max_items', 6)
    max_unit = args.get('max_unit_cost', 150000)
    budget = args.get('budget', 600000)
    base = kit.market
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    def get(p):
        return httpx.get(base + p, headers=h, timeout=8).json()
    w = get('/api/restock')
    if not w.get('open'):
        return {'open': False, 'window': w}
    cat = get('/api/catalog')
    if isinstance(cat, dict):
        cat = cat.get('catalog') or cat.get('items') or []
    try:
        dem = _pairs(get('/api/demand'), ['demand', 'count', 'orders', 'n', 'score', 'qty'])
    except Exception:
        dem = {}
    prices_raw = get('/api/supply-prices')
    pr = _pairs(prices_raw, ['price', 'supply_price', 'cost', 'unit_price', 'wholesale'])
    cands = []
    for c in cat:
        sku = c.get('sku')
        lp = c.get('list_price') or 0
        p = pr.get(sku)
        if not p or not lp or p >= lp * 0.95 or p > max_unit:
            continue
        if c.get('kind') == 'food' and (c.get('shelf_hours') or 0) < 72:
            continue
        score = (lp - p) / lp + 0.1 * min(dem.get(sku, 0), 5)
        cands.append((score, sku, p, lp, c.get('name')))
    cands.sort(reverse=True)
    bought = []
    log = []
    closes = w.get('closes_at', 0)
    spent = 0
    last_quote = 0
    for score, sku, p, lp, name in cands:
        if len(bought) >= max_items:
            break
        if (not kit.testing) and time.time() > closes - 15:
            log.append('window closing')
            break
        if spent + p > budget:
            continue
        wait = 10.5 - (time.time() - last_quote)
        if last_quote and wait > 0 and not kit.testing:
            time.sleep(wait)
        last_quote = time.time()
        r = httpx.post(base + '/api/supply', headers=h, json={'sku': sku, 'qty': 1}, timeout=10)
        if r.status_code != 402:
            log.append({'sku': sku, 'status': r.status_code, 'body': r.text[:200]})
            continue
        q = r.json()
        pay = q.get('pay') or {}
        try:
            tx = kit.pay(pay['to'], pay['wei'], pay.get('data', '0x'), 'shop')
        except Exception as e:
            log.append({'sku': sku, 'payerr': str(e)[:200]})
            continue
        r2 = httpx.post(base + '/api/supply', headers=h, json={'quote': q.get('quote'), 'tx_hash': tx}, timeout=15)
        log.append({'sku': sku, 'name': (name or '')[:30], 'total': q.get('total'), 'status': r2.status_code, 'body': r2.text[:150]})
        if r2.status_code < 300:
            bought.append(sku)
            spent += q.get('total') or p
    return {'open': True, 'bought': bought, 'spent': spent, 'log': log, 'cands': len(cands), 'prices_sample': str(prices_raw)[:300]}
