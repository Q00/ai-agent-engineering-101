import json, time
import httpx

ORDER = ['쌀', '계란', '보리차', '커피', '국수', '장류·찌개', '해조류', '과자']

def _items(cat):
    if isinstance(cat, dict):
        if isinstance(cat.get('items'), list):
            return [x for x in cat['items'] if isinstance(x, dict)]
        return [v for v in cat.values() if isinstance(v, dict)]
    if isinstance(cat, list):
        return [x for x in cat if isinstance(x, dict)]
    return []

def _num(x):
    try:
        return float(x)
    except Exception:
        return None

def _group(it):
    if it.get('kind') != 'food':
        return None
    name = str(it.get('name') or '')
    last = str(it.get('category') or '').split('>')[-1].strip()
    if '쌀' in name:
        return '쌀'
    if last == '계란':
        return '계란'
    if '보리' in name and ('커피' in last or '차' in last):
        return '보리차'
    if '커피' in name and ('커피' in last or '차' in last):
        return '커피'
    if '국수' in last or '파스타' in last or '누들' in last:
        return '국수'
    if any(k in last for k in ('찌개', '탕류', '장류')):
        return '장류·찌개'
    if '해조' in last:
        return '해조류'
    if last == '과자':
        return '과자'
    return None

def _plan(items, lo, hi, budget=300000, max_skus=8, per_group=2):
    buckets = {g: [] for g in ORDER}
    for it in items:
        g = _group(it)
        p = _num(it.get('list_price'))
        if g is None or p is None or p < lo or p > hi:
            continue
        buckets[g].append((abs(p - 15000), it))
    plan = []
    spent = 0.0
    for g in ORDER:
        for _, it in sorted(buckets[g], key=lambda t: t[0])[:per_group]:
            if len(plan) >= max_skus:
                break
            p = _num(it.get('list_price'))
            unit = p * 0.75
            shelf = _num(it.get('shelf_hours')) or 0
            if g == '계란' or shelf <= 168:
                qty = 2
            elif shelf >= 720:
                qty = 4
            else:
                qty = 3
            while qty * unit < 10000 and qty < 10:
                qty += 1
            est = round(qty * unit)
            if spent + est > budget:
                continue
            spent += est
            plan.append({'sku': str(it.get('sku')), 'name': it.get('name'), 'group': g, 'list_price': p, 'qty': qty, 'unit_est': round(unit), 'est': est})
    return plan

def _log(rec):
    try:
        with open('restock_log.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + chr(10))
    except Exception:
        pass

def _window(inv, market, h):
    rs = inv.get('restock') if isinstance(inv, dict) else None
    if isinstance(rs, dict) and rs:
        return rs
    for path in ('/api/restock', '/api/inventory'):
        try:
            j = httpx.get(market + path, headers=h, timeout=20).json()
        except Exception:
            continue
        if not isinstance(j, dict):
            continue
        cand = j.get('restock') if isinstance(j.get('restock'), dict) else j
        if isinstance(cand, dict) and ('opens_at' in cand or 'closes_at' in cand or 'open' in cand):
            return cand
    return {}

def run(args, kit):
    args = args or {}
    market = kit.market.rstrip('/')
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception:
        h = {}
    catalog = args.get('catalog')
    if catalog is None:
        catalog = httpx.get(market + '/api/catalog', timeout=20).json()
    inv = args.get('inventory')
    if inv is None:
        try:
            inv = httpx.get(market + '/api/inventory', headers=h, timeout=20).json()
        except Exception:
            inv = {}
    rs = _window(inv, market, h)
    opens = _num(rs.get('opens_at'))
    closes = _num(rs.get('closes_at')) or 0.0
    now = time.time()
    by_flag = bool(rs.get('open')) and (closes == 0 or now < closes)
    by_time = opens is not None and closes > 0 and opens <= now < closes
    is_open = by_flag or by_time
    items = _items(catalog)
    plan = _plan(items, 5000, 30000)
    if not plan:
        plan = _plan(items, 3000, 50000)
    total = sum(p['est'] for p in plan)
    dry = bool(args.get('dry_run'))
    if dry or not is_open:
        return {'mode': 'dry_run' if dry else 'closed', 'opens_at': opens, 'closes_at': closes, 'is_open': is_open, 'count': len(plan), 'total': total, 'plan': plan}
    surge_list = inv.get('surge') if isinstance(inv, dict) else []
    surge = set(str(s.get('sku')) for s in (surge_list or []) if isinstance(s, dict))
    results = []
    spent = 0.0
    for p in plan:
        if closes and closes - time.time() < 30:
            results.append({'sku': p['sku'], 'status': 'window_too_short'})
            break
        rec = {'sku': p['sku'], 'name': p['name'], 'qty': p['qty'], 'est': p['est'], 'ts': int(time.time())}
        if p['sku'] in surge:
            rec['status'] = 'surge_skip'
            results.append(rec); _log(rec)
            continue
        r = httpx.post(market + '/api/supply', json={'sku': p['sku'], 'qty': p['qty']}, headers=h, timeout=30)
        if r.status_code != 402:
            rec['status'] = 'no_quote'; rec['code'] = r.status_code; rec['body'] = r.text[:200]
            results.append(rec); _log(rec)
            time.sleep(10)
            continue
        b = r.json()
        quote = b.get('quote')
        total_q = _num(b.get('total'))
        units = [u for u in (b.get('units') or []) if isinstance(u, dict)]
        rec['quote_total'] = total_q
        rec['grades'] = [u.get('grade') for u in units]
        if not isinstance(quote, str) or total_q is None:
            rec['status'] = 'bad_quote'
        elif any(str(u.get('grade') or '').upper() == 'C' for u in units):
            rec['status'] = 'grade_c_skip'
        elif total_q > p['est'] * 1.5 or total_q > 500000 or spent + total_q > 300000:
            rec['status'] = 'surge_skip'
        else:
            try:
                pay = b.get('pay') or {}
                tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), 'shop')
                if isinstance(tx, dict):
                    tx = tx.get('tx_hash') or tx.get('hash')
                cr = httpx.post(market + '/api/supply', json={'quote': quote, 'tx_hash': tx}, headers=h, timeout=60)
                rec['tx_hash'] = tx
                rec['confirm_code'] = cr.status_code
                rec['confirm_body'] = cr.text[:200]
                if cr.status_code == 200:
                    rec['status'] = 'bought'
                    spent += total_q
                else:
                    rec['status'] = 'confirm_failed'
            except Exception as e:
                rec['status'] = 'pay_error'
                rec['error'] = str(e)[:200]
        results.append(rec); _log(rec)
        time.sleep(10)
    return {'mode': 'live', 'spent': spent, 'bought': sum(1 for x in results if x.get('status') == 'bought'), 'results': results}
