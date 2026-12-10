import json, time, httpx

EXCL = ['보리', '커피', '원두', '계란', '달걀', '참치액', '맛술', '주스', '음료', '사리', '찌개', '토닉', '탄산']
GROUPS = [
    ('라면', 'dry', ['라면'], ['라면']),
    ('생수', 'dry', ['생수', '샘물'], []),
    ('즉석식품', 'dry', ['햇반', '즉석밥', '카레', '짜장'], ['카레', '짜장']),
    ('통조림', 'dry', ['통조림', '참치캔', '꽁치'], ['통조림']),
    ('식용유', 'dry', ['식용유', '참기름', '올리브유'], ['오일']),
    ('양념', 'dry', ['설탕', '소금', '간장', '고추장', '된장'], ['소스', '양념', '조미료', '허브']),
    ('차', 'dry', ['녹차', '옥수수차', '현미차', '허브차'], ['차']),
    ('두부', 'fresh', ['두부'], []),
    ('김치', 'fresh', ['김치'], []),
    ('빵', 'fresh', ['식빵', '빵'], ['빵']),
]
MAX_SKUS = 6

def as_list(cat):
    if isinstance(cat, dict):
        for k in ('items', 'catalog', 'skus', 'data'):
            if isinstance(cat.get(k), list):
                return cat[k]
        return [dict(v, sku=v.get('sku', k)) for k, v in cat.items() if isinstance(v, dict)]
    return cat or []

def match(it, name_kw, cat_kw):
    name = it.get('name') or ''
    cat = (it.get('category') or '').split('>')[-1]
    if any(x in name for x in EXCL):
        return False
    if any(k in name for k in name_kw):
        return True
    return any(k in cat for k in cat_kw)

def select(cat, held):
    pool = []
    for it in cat:
        if not isinstance(it, dict) or it.get('kind') != 'food':
            continue
        sku = it.get('sku')
        lp = float(it.get('list_price') or 0)
        if not sku or sku in held or lp < 3000 or lp > 50000:
            continue
        pool.append(it)
    plan, used, total = [], set(), 0
    for _ in range(2):
        for name, kind, name_kw, cat_kw in GROUPS:
            if len(plan) >= MAX_SKUS:
                break
            cands = []
            for it in pool:
                sh = float(it.get('shelf_hours') or 0)
                if it['sku'] in used or not match(it, name_kw, cat_kw):
                    continue
                if kind == 'dry' and sh < 720:
                    continue
                if kind == 'fresh' and sh > 168:
                    continue
                cands.append(it)
            if not cands:
                continue
            cands.sort(key=lambda i: abs(float(i['list_price']) - 15000))
            pick = cands[0]
            lp = float(pick['list_price'])
            qty = 3 if kind == 'dry' else 1
            est = round(lp * 0.75 * qty)
            while est < 10000 and qty < 5:
                qty += 1
                est = round(lp * 0.75 * qty)
            if total + est > 300000:
                continue
            plan.append({'group': name, 'sku': pick['sku'], 'name': pick.get('name'), 'list_price': lp, 'shelf_hours': float(pick.get('shelf_hours') or 0), 'qty': qty, 'est': est})
            used.add(pick['sku'])
            total += est
    return plan, total

def fetch(market, path, h=None):
    return httpx.get(market + path, headers=h or {}, timeout=20).json()

def run(args, kit):
    t0 = time.time()
    market = kit.market.rstrip('/')
    try:
        h = {'authorization': 'Bearer ' + kit.token('shop')}
    except Exception:
        h = {}
    cat = as_list(args.get('catalog') or fetch(market, '/api/catalog'))
    inv = args.get('inventory') or fetch(market, '/api/inventory', h)
    win = inv.get('restock') or {}
    held = set(str(u.get('sku')) for u in (inv.get('units') or []) if isinstance(u, dict) and u.get('sku'))
    plan, est_total = select(cat, held)
    if args.get('dry_run'):
        return {'window': win, 'dry_run': True, 'in_window': bool(win.get('open')), 'plan': plan, 'est_total': est_total, 'held_count': len(held), 'mode': 'dry_run'}
    if not win.get('open'):
        return {'ok': False, 'error': 'window closed', 'plan': plan}
    closes = float(win.get('closes_at') or 0)
    out, spent = [], 0
    last = [0.0]

    def pace():
        gap = time.time() - last[0]
        if gap < 11:
            time.sleep(11 - gap)
        last[0] = time.time()

    def supply(body):
        r = httpx.post(market + '/api/supply', json=body, headers=h, timeout=30)
        tries = 0
        while r.status_code == 429 and tries < 2:
            try:
                wait = float((r.json() or {}).get('wait') or 0)
            except Exception:
                wait = 0
            time.sleep(wait + 1)
            tries += 1
            pace()
            r = httpx.post(market + '/api/supply', json=body, headers=h, timeout=30)
        return r

    for p in plan:
        rec = {'group': p['group'], 'sku': p['sku'], 'qty': p['qty'], 'est': p['est'], 'shelf_hours': p['shelf_hours']}
        if closes - time.time() < 30 or time.time() - t0 > 140:
            rec['result'] = 'skipped_time'
            out.append(rec)
            break
        pace()
        r = supply({'sku': p['sku'], 'qty': p['qty']})
        if r.status_code != 402:
            rec.update({'result': 'no_quote', 'status': r.status_code, 'body': r.text[:200]})
            out.append(rec)
            continue
        b = r.json()
        quote = b.get('quote')
        if isinstance(quote, dict):
            quote = quote.get('quote') or quote.get('id')
        pay = b.get('pay') or {}
        total = int(b.get('total') or 0)
        grades = [str(u.get('grade', '')) for u in (b.get('units') or []) if isinstance(u, dict)]
        rec.update({'total': total, 'grades': grades, 'quote_at': time.time()})
        sh = p['shelf_hours']
        if 'C' in grades and 0 < sh < 720:
            rec['result'] = 'skip_grade_C'
            out.append(rec)
            continue
        if total > p['est'] * 1.5:
            rec['result'] = 'skip_surge'
            out.append(rec)
            continue
        if spent + total > 300000:
            rec['result'] = 'skip_cap'
            out.append(rec)
            continue
        tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data', '0x'), 'shop')
        tx_hash = tx if isinstance(tx, str) else str((tx or {}).get('hash', ''))
        rec['tx_hash'] = tx_hash
        more = 11 - (time.time() - rec['quote_at'])
        if more > 0:
            time.sleep(more)
        last[0] = time.time()
        c = supply({'quote': quote, 'tx_hash': tx_hash})
        rec['confirm_status'] = c.status_code
        rec['confirm_body'] = c.text[:200]
        if c.status_code in (200, 201):
            rec['result'] = 'bought'
            spent += total
        else:
            rec['result'] = 'confirm_failed'
        out.append(rec)

    with open('restock_log.jsonl', 'a', encoding='utf-8') as f:
        for rec in out:
            f.write(json.dumps(dict(rec, ts=time.time()), ensure_ascii=False) + '\n')
    return {'ok': True, 'window': win, 'spent': spent, 'results': out, 'est_total': est_total}
