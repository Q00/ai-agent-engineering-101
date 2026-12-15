import json, time, os
import httpx

FOOD_CAP = 30000
RESTOCK_CAP = 100000
UNSOLD_CAP = 400000
MIN_LIFE = 12 * 3600
MAX_QTY = 3
MAX_SKUS = 12

def _load(path, default):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)

def run(args, kit):
    now = int(time.time())
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    m = kit.market
    c = httpx.Client(timeout=30)
    rs = c.get(m + '/api/restock', headers=h).json()
    if not rs.get('open_now'):
        return {'bought': [], 'skipped': [], 'total': 0, 'seconds_left': 0, 'note': 'restock closed'}
    closes = now + int(rs.get('seconds_left', 0))
    opens_at = str(rs.get('opens_at', ''))
    log = _load('restock_log.json', {})
    spent_here = int(log.get(opens_at, {}).get('total', 0))
    plan = _load('stock_plan.json', [])
    inv = c.get(m + '/api/inventory', headers=h).json()
    units = inv.get('units', []) if isinstance(inv, dict) else inv
    have = {}
    unsold_cost = 0
    for u in units:
        if u.get('kind') != 'food':
            continue
        if u.get('expires_at', 0) - now < MIN_LIFE:
            continue
        have[u['sku']] = have.get(u['sku'], 0) + 1
        unsold_cost += int(u.get('unit_cost', 0))
    bought, skipped, total = [], [], 0
    market_address = c.get(m + '/api/chain', headers=h).json().get('market_address')
    credit_wei = int(c.get(m + '/api/chain', headers=h).json().get('credit_wei'))
    kinds = 0
    for p in plan:
        if kinds >= MAX_SKUS:
            break
        if closes - time.time() < 25 or time.time() - now > 150:
            skipped.append({'sku': 'stop', 'reason': 'time'})
            break
        sku = p['sku']
        target = int(p.get('target', 0))
        need = min(MAX_QTY, target - have.get(sku, 0))
        if need <= 0:
            continue
        cap = min(FOOD_CAP, int(p.get('max_unit_cost', FOOD_CAP)))
        quote_r = c.post(m + '/api/supply', headers=h, json={'sku': sku, 'qty': need})
        if quote_r.status_code == 429:
            time.sleep(10)
            quote_r = c.post(m + '/api/supply', headers=h, json={'sku': sku, 'qty': need})
        if quote_r.status_code != 402:
            skipped.append({'sku': sku, 'reason': 'quote ' + str(quote_r.status_code)})
            continue
        q = quote_r.json()
        quote = q.get('quote')
        units_q = q.get('units', [])
        if not quote or not units_q or any(x.get('kind') != 'food' for x in units_q):
            skipped.append({'sku': sku, 'reason': 'not food or no quote'})
            continue
        if any(int(x.get('cost', 0)) > cap for x in units_q):
            skipped.append({'sku': sku, 'reason': 'cost over cap'})
            continue
        if any(int(x.get('expires_at', 0)) - now < MIN_LIFE for x in units_q):
            skipped.append({'sku': sku, 'reason': 'expiry under 12h'})
            continue
        qtotal = int(q.get('total', 0))
        if spent_here + total + qtotal > RESTOCK_CAP:
            skipped.append({'sku': sku, 'reason': 'restock cap'})
            continue
        new_cost = sum(int(x.get('cost', 0)) for x in units_q)
        if unsold_cost + new_cost > UNSOLD_CAP:
            skipped.append({'sku': sku, 'reason': 'unsold cap'})
            continue
        pay = q.get('pay', {})
        if pay.get('to', '').lower() != str(market_address).lower():
            skipped.append({'sku': sku, 'reason': 'pay.to mismatch'})
            continue
        if int(pay.get('wei', 0)) != qtotal * credit_wei:
            skipped.append({'sku': sku, 'reason': 'wei mismatch'})
            continue
        tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), role='shop')
        r2 = None
        for _ in range(3):
            r2 = c.post(m + '/api/supply', headers=h, json={'quote': quote, 'tx_hash': tx})
            if r2.status_code != 503:
                break
            time.sleep(5)
        if r2 is None or r2.status_code >= 300:
            _save('restock_log.json', log)
            return {'bought': bought, 'skipped': skipped, 'total': total, 'seconds_left': int(closes - time.time()), 'stopped': {'sku': sku, 'quote': quote, 'tx': tx, 'status': r2.status_code if r2 else None}}
        total += qtotal
        unsold_cost += new_cost
        kinds += 1
        have[sku] = have.get(sku, 0) + need
        bought.append({'sku': sku, 'qty': need, 'total': qtotal})
        spent_here += qtotal
        log.setdefault(opens_at, {'total': 0})
        log[opens_at]['total'] = spent_here
        _save('restock_log.json', log)
    _save('restock_log.json', log)
    return {'bought': bought, 'skipped': skipped, 'total': total, 'seconds_left': int(closes - time.time())}
