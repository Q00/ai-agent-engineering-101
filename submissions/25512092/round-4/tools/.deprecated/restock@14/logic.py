import json, math, time
import httpx

def _last(c):
    return str(c or '').split('>')[-1].strip()

def _num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d

GROUPS = [
    ('쌀', lambda c, n: '곡물' in c and '쌀' in n),
    ('계란', lambda c, n: '계란' in c),
    ('보리차', lambda c, n: '커피/차' in c and '보리' in n),
    ('커피', lambda c, n: '커피/차' in c and '커피' in n),
    ('국수', lambda c, n: '국수' in c or '파스타' in c or '누들' in c),
    ('장류찌개', lambda c, n: '찌개' in c or '탕' in c or '장류' in c),
    ('해조류', lambda c, n: '해조' in c),
    ('과자', lambda c, n: c.endswith('과자')),
    ('장기식품', lambda c, n: True),
]

def _items(cat):
    if isinstance(cat, dict):
        cat = cat.get('items') or cat.get('catalog') or []
    return [x for x in (cat or []) if isinstance(x, dict)]

def _plan(items, budget=300000, max_sku=8):
    picked = []
    used = {}
    seen = set()
    spent = 0.0
    for gname, pred in GROUPS:
        if len(picked) >= max_sku:
            break
        cands = []
        for it in items:
            if it.get('kind') != 'food':
                continue
            sku = str(it.get('sku') or '')
            if not sku or sku in seen:
                continue
            lp = _num(it.get('list_price'))
            sh = _num(it.get('shelf_hours'))
            if lp < 3000 or lp > 50000:
                continue
            if gname == '장기식품' and sh < 720:
                continue
            c = _last(it.get('category'))
            n = str(it.get('name') or '')
            if not pred(c, n):
                continue
            cands.append((abs(lp - 15000), sku, it))
        cands.sort(key=lambda t: t[0])
        for _, sku, it in cands:
            if used.get(gname, 0) >= 2 or len(picked) >= max_sku:
                break
            lp = _num(it.get('list_price'))
            sh = _num(it.get('shelf_hours'))
            est = lp * 0.75
            base = 3 if sh >= 720 else 1
            cap = 5 if sh >= 720 else 2
            qty = min(max(base, int(math.ceil(10000.0 / est))), cap)
            cost = est * qty
            if spent + cost > budget:
                continue
            picked.append({'sku': sku, 'name': str(it.get('name') or ''), 'group': gname, 'qty': qty, 'list_price': lp, 'shelf_hours': sh, 'est_cost': round(cost)})
            spent += cost
            used[gname] = used.get(gname, 0) + 1
            seen.add(sku)
    return picked

def _buy(client, base, headers, p, kit):
    r = client.post(base + '/api/supply', headers=headers, json={'sku': p['sku'], 'qty': p['qty']})
    if r.status_code != 402:
        return {'sku': p['sku'], 'status': 'no_quote', 'code': r.status_code, 'body': r.text[:200]}
    b = r.json()
    quote = b.get('quote')
    total = _num(b.get('total'), -1)
    units = [u for u in (b.get('units') or []) if isinstance(u, dict)]
    grades = [str(u.get('grade')) for u in units]
    pay = b.get('pay') or {}
    rec = {'sku': p['sku'], 'qty': p['qty'], 'total': total, 'grades': grades, 'list_price': p['list_price']}
    if any(g == 'C' for g in grades):
        rec['status'] = 'skip_grade_C'
        return rec
    if total < 0 or total > p['list_price'] * p['qty'] * 0.9:
        rec['status'] = 'skip_surge'
        return rec
    if not quote or not pay.get('to'):
        rec['status'] = 'bad_quote'
        return rec
    tx = kit.pay(pay['to'], int(_num(pay.get('wei'))), pay.get('data') or '0x', 'shop')
    rec['tx_hash'] = tx
    r2 = client.post(base + '/api/supply', headers=headers, json={'quote': quote, 'tx_hash': tx})
    rec['confirm_code'] = r2.status_code
    rec['confirm_body'] = r2.text[:300]
    rec['status'] = 'bought' if r2.status_code < 300 else 'confirm_failed'
    return rec

def run(args, kit):
    args = args or {}
    base = kit.market.rstrip('/')
    with httpx.Client(timeout=30) as client:
        inv = args.get('inventory')
        if inv is None:
            inv = client.get(base + '/api/inventory').json()
        cat = args.get('catalog')
        if cat is None:
            cat = client.get(base + '/api/catalog').json()
        items = _items(cat)
        rs = inv.get('restock') or {}
        opened = bool(rs.get('open'))
        closes = _num(rs.get('closes_at'))
        plan = _plan(items)
        est_total = sum(p['est_cost'] for p in plan)
        if args.get('dry_run') or not opened:
            return {'mode': 'dry_run', 'window_open': opened, 'opens_at': rs.get('opens_at'), 'closes_at': rs.get('closes_at'), 'count': len(plan), 'est_total': est_total, 'plan': plan}
        headers = {'authorization': 'Bearer ' + kit.token('shop')}
        results = []
        for i, p in enumerate(plan):
            if closes - time.time() < 30:
                results.append({'status': 'stopped_window_end'})
                break
            try:
                rec = _buy(client, base, headers, p, kit)
            except Exception as e:
                rec = {'sku': p['sku'], 'status': 'error', 'err': str(e)[:200]}
            results.append(rec)
            if i < len(plan) - 1:
                time.sleep(10)
    with open('restock_log.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'t': int(time.time()), 'results': results}, ensure_ascii=False) + chr(10))
    return {'mode': 'live', 'count': len(plan), 'results': results}
