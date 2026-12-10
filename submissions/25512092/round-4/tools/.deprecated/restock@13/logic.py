import json
import math
import time
import httpx

ORDER = ['rice', 'egg', 'barley', 'coffee', 'noodle', 'jang', 'sea', 'snack', 'bread']
NOODLE = ['국수', '파스타', '누들']
JANG = ['찌개', '탕류', '장류']
SEA_KEYS = ['김', '미역', '다시마', '톳', '해조', '파래']
CAP_WINDOW = 300000
MIN_SKU = 10000
LOG = 'restock_log.jsonl'


def classify(it):
    if it.get('kind') != 'food':
        return None
    name = it.get('name') or ''
    cat = it.get('category') or ''
    last = cat.split('>')[-1].strip()
    parts = [p.strip() for p in last.split('/')]
    if last == '곡물' and '쌀' in name:
        return 'rice'
    if '계란' in parts:
        return 'egg'
    if last == '커피/차' or '커피' in parts or '차' in parts:
        if '보리' in name:
            return 'barley'
        if '커피' in name:
            return 'coffee'
        return None
    if any(p in NOODLE for p in parts):
        return 'noodle'
    if any(p in JANG for p in parts):
        return 'jang'
    if '해조류' in last and any(k in name for k in SEA_KEYS):
        return 'sea'
    if '과자' in parts:
        return 'snack'
    if '빵' in parts:
        return 'bread'
    return None


def make_plan(items, lo=3000, hi=50000):
    by = {g: [] for g in ORDER}
    for it in items:
        if not isinstance(it, dict) or not it.get('sku'):
            continue
        g = classify(it)
        lp = it.get('list_price') or 0
        if g is None or not (lo <= lp <= hi):
            continue
        by[g].append(it)
    for g in ORDER:
        by[g].sort(key=lambda x: abs((x.get('list_price') or 0) - 15000))
    plan = []
    total = 0
    used = set()
    for r in range(3):
        for g in ORDER:
            if len(plan) >= 8 or r >= len(by[g]):
                continue
            it = by[g][r]
            if it['sku'] in used:
                continue
            shelf = it.get('shelf_hours') or 0
            lp = it['list_price']
            qty = 5 if shelf >= 720 else 2
            need = int(math.ceil(MIN_SKU / (lp * 0.75)))
            if need > qty:
                qty = min(need, 10)
            est = int(round(qty * lp * 0.75))
            if total + est > CAP_WINDOW:
                continue
            plan.append({'sku': it['sku'], 'name': it.get('name'), 'category': it.get('category'), 'list_price': lp, 'qty': qty, 'est': est, 'group': g})
            used.add(it['sku'])
            total += est
    return plan, total


def _hdr(kit):
    return {'authorization': 'Bearer ' + kit.token('shop')}


def _get(kit, path):
    r = httpx.get(kit.market.rstrip('/') + path, headers=_hdr(kit), timeout=30)
    r.raise_for_status()
    return r.json()


def _log(rec):
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass


def run(args, kit):
    args = args or {}
    if kit.testing and 'catalog' in args:
        cat = args['catalog']
        inv = args.get('inventory') or {}
    else:
        cat = _get(kit, '/api/catalog')
        inv = _get(kit, '/api/inventory')
    if isinstance(cat, dict):
        items = cat.get('items') or cat.get('catalog') or []
    else:
        items = cat or []
    rs = (inv or {}).get('restock') or {}
    is_open = bool(rs.get('open'))
    closes = float(rs.get('closes_at') or 0)
    plan, est_total = make_plan(items)
    if not plan:
        plan, est_total = make_plan(items, 1, 10**9)
    if args.get('dry_run') or not is_open:
        return {'ok': True, 'dry_run': True, 'window_open': is_open, 'purchases': [{'sku': p['sku'], 'name': p['name'], 'category': p['category'], 'qty': p['qty'], 'estimated': p['est']} for p in plan], 'total_estimated': est_total}

    market = kit.market.rstrip('/')
    hdr = _hdr(kit)
    spent = 0
    out = []
    for i, p in enumerate(plan):
        rec = {'sku': p['sku'], 'name': p['name'], 'qty': p['qty'], 'group': p['group'], 'time': int(time.time())}
        if closes - time.time() < 30:
            rec['skipped'] = 'window almost closed'
            out.append(rec)
            _log(rec)
            break
        try:
            r = httpx.post(market + '/api/supply', json={'sku': p['sku'], 'qty': p['qty']}, headers=hdr, timeout=30)
            if r.status_code != 402:
                rec['status'] = r.status_code
                rec['body'] = r.text[:200]
            else:
                b = r.json()
                quote = b.get('quote')
                total = int(b.get('total') or 0)
                pay = b.get('pay') or {}
                units = b.get('units') or []
                grades = [str(u.get('grade')) for u in units if isinstance(u, dict)]
                rec.update({'quote_total': total, 'grades': grades})
                if not isinstance(quote, str) or not quote:
                    rec['skipped'] = 'bad quote'
                elif any(g.upper() == 'C' for g in grades):
                    rec['skipped'] = 'grade C'
                elif p['list_price'] and total > 0.9 * p['list_price'] * p['qty']:
                    rec['skipped'] = 'surge'
                elif spent + total > CAP_WINDOW:
                    rec['skipped'] = 'window cap'
                else:
                    tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data') or '0x', 'shop')
                    rec['tx_hash'] = tx
                    c = httpx.post(market + '/api/supply', json={'quote': quote, 'tx_hash': tx}, headers=hdr, timeout=120)
                    rec['confirm'] = c.status_code
                    rec['body'] = c.text[:300]
                    if c.status_code < 300:
                        spent += total
                        rec['ok'] = True
        except Exception as e:
            rec['error'] = str(e)[:200]
        _log(rec)
        out.append(rec)
        if i < len(plan) - 1:
            time.sleep(10)
    return {'ok': True, 'window_open': True, 'spent': spent, 'results': out}
