import httpx, time, random

def run(args, kit):
    max_items = args.get('max_items', 6)
    ratio = args.get('max_ratio', 0.92)
    budget = args.get('budget', 500000)
    lo = args.get('min_price', 4000)
    hi = args.get('max_price', 80000)
    base = kit.market
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    w = httpx.get(base + '/api/restock', headers=h, timeout=8).json()
    if not w.get('open'):
        return {'open': False, 'window': w}
    cat = httpx.get(base + '/api/catalog', headers=h, timeout=10).json()
    if isinstance(cat, dict):
        cat = cat.get('catalog') or cat.get('items') or []
    cands = []
    for c in cat:
        lp = c.get('list_price') or 0
        if lp < lo or lp > hi:
            continue
        if c.get('kind') == 'food' and (c.get('shelf_hours') or 0) < 720:
            continue
        cands.append(c)
    random.shuffle(cands)
    closes = w.get('closes_at', 0)
    bought = []
    log = []
    spent = 0
    last = 0
    tries = 0
    for c in cands:
        if len(bought) >= max_items or tries >= 14:
            break
        if (not kit.testing) and time.time() > closes - 20:
            log.append('closing')
            break
        wait = 10.5 - (time.time() - last)
        if last and wait > 0 and not kit.testing:
            time.sleep(wait)
        last = time.time()
        tries += 1
        r = httpx.post(base + '/api/supply', headers=h, json={'sku': c['sku'], 'qty': 1}, timeout=10)
        if r.status_code != 402:
            log.append({'sku': c['sku'], 'st': r.status_code, 'b': r.text[:120]})
            if r.status_code == 429:
                break
            continue
        q = r.json()
        total = q.get('total') or 10**9
        if total > c['list_price'] * ratio or spent + total > budget:
            log.append({'sku': c['sku'], 'skip': total, 'list': c['list_price']})
            continue
        pay = q.get('pay') or {}
        try:
            tx = kit.pay(pay['to'], pay['wei'], pay.get('data', '0x'), 'shop')
        except Exception as e:
            log.append({'sku': c['sku'], 'payerr': str(e)[:150]})
            continue
        r2 = httpx.post(base + '/api/supply', headers=h, json={'quote': q.get('quote'), 'tx_hash': tx}, timeout=20)
        log.append({'sku': c['sku'], 'name': c['name'][:25], 'total': total, 'list': c['list_price'], 'st': r2.status_code})
        if r2.status_code < 300:
            bought.append(c['sku'])
            spent += total
    return {'open': True, 'bought': bought, 'spent': spent, 'log': log}
