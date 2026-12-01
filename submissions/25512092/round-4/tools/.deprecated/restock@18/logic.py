import json, math, time
import httpx

ORDER = ['쌀', '보리차', '커피', '국수', '장류', '해조류', '과자', '계란']
MAX_SKUS = 8
WINDOW_CAP = 300000
MIN_SPEND = 10000
EGG_WORDS = ('계란', '달걀', '유정란')
EXCLUDE = ('우유', '두유', '요구르트', '음료')

def _num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d

def _cat(it):
    c = it.get('category', '')
    if isinstance(c, (list, tuple)):
        c = '/'.join(str(x) for x in c)
    return str(c)

def _group(it):
    name = str(it.get('name', ''))
    cat = _cat(it)
    if any(x in name for x in EXCLUDE) and not any(w in name for w in EGG_WORDS):
        return None
    if '쌀' in name or '쌀' in cat or '백미' in name:
        return '쌀'
    if '보리' in name and '차' in cat:
        return '보리차'
    if '커피' in name and ('커피' in cat or '차' in cat):
        return '커피'
    if any(k in cat for k in ('국수', '파스타', '누들')):
        return '국수'
    if any(k in cat for k in ('찌개', '탕', '장류')):
        return '장류'
    if '해조' in cat:
        return '해조류'
    if '과자' in cat:
        return '과자'
    if any(w in name for w in EGG_WORDS):
        return '계란'
    return None

def _candidates(cat, lo, hi):
    out = {g: [] for g in ORDER}
    for it in cat:
        if it.get('kind') != 'food':
            continue
        lp = _num(it.get('list_price'), -1)
        if lp <= 0 or lp < lo or lp > hi:
            continue
        g = _group(it)
        if g:
            out[g].append(it)
    for g in ORDER:
        out[g].sort(key=lambda x: abs(_num(x.get('list_price')) - 15000))
    return out

def _plan(cat):
    stages = [(5000, 30000), (3000, 50000), (1, 10 ** 9)]
    for si, (lo, hi) in enumerate(stages):
        cands = _candidates(cat, lo, hi)
        picks = []
        for rnd in range(2):
            for g in ORDER:
                if rnd < len(cands[g]) and len(picks) < MAX_SKUS:
                    picks.append((g, cands[g][rnd]))
        if picks:
            return picks, si + 1
    return [], 0

def _qty(it):
    lp = _num(it.get('list_price'))
    est = lp * 0.75
    sh = _num(it.get('shelf_hours'))
    if sh >= 720:
        base, cap = 3, 5
    else:
        base, cap = 1, 2
    need = math.ceil(MIN_SPEND / est) if est > 0 else base
    qty = min(cap, max(base, need))
    return qty, round(est * qty)

def _window(kit, inventory):
    inv = inventory
    if inv is None:
        try:
            inv = httpx.get(kit.market + '/api/inventory', timeout=20).json()
        except Exception:
            inv = {}
    r = inv.get('restock') if isinstance(inv, dict) else None
    if not isinstance(r, dict):
        try:
            r = httpx.get(kit.market + '/api/restock', timeout=20).json()
        except Exception:
            r = {}
    if not isinstance(r, dict):
        r = {}
    return {'opens_at': _num(r.get('opens_at')), 'closes_at': _num(r.get('closes_at')), 'open': bool(r.get('open'))}

def _catalog(kit, catalog):
    c = catalog
    if c is None:
        c = httpx.get(kit.market + '/api/catalog', timeout=20).json()
    if isinstance(c, dict):
        c = c.get('items') or list(c.values())
    return [x for x in c if isinstance(x, dict)]

def _log(kit, rec):
    if kit.testing:
        return
    try:
        with open('restock_log.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + chr(10))
    except Exception:
        pass

def _quote(kit, sku, qty):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.post(kit.market + '/api/supply', json={'sku': sku, 'qty': qty}, headers=h, timeout=30)
    if r.status_code != 402:
        return None, 'status %d %s' % (r.status_code, r.text[:160])
    b = r.json()
    q = b.get('quote')
    if not isinstance(q, str):
        return None, 'quote not string'
    grades = [str(u.get('grade', '')).upper() for u in (b.get('units') or []) if isinstance(u, dict)]
    return {'quote': q, 'total': _num(b.get('total')), 'grades': grades, 'pay': b.get('pay') or {}}, ''

def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry_run'))
    win = _window(kit, args.get('inventory'))
    cat = _catalog(kit, args.get('catalog'))
    picks, stage = _plan(cat)
    plan = []
    budget = 0
    for g, it in picks:
        qty, est = _qty(it)
        if budget + est > WINDOW_CAP:
            continue
        budget += est
        plan.append({'group': g, 'sku': it.get('sku'), 'name': it.get('name'), 'list_price': _num(it.get('list_price')), 'shelf_hours': _num(it.get('shelf_hours')), 'qty': qty, 'est': est})
    now = time.time()
    in_window = win['closes_at'] > 0 and win['opens_at'] <= now < win['closes_at']
    res = {'window': win, 'stage': stage, 'dry_run': dry, 'in_window': in_window, 'plan': plan, 'est_total': budget, 'bought': [], 'skipped': []}
    if dry or not in_window:
        res['mode'] = 'dry_run' if dry else 'closed_plan_only'
        return res
    res['mode'] = 'live'
    spent = 0.0
    for i, p in enumerate(plan):
        if len(res['bought']) >= MAX_SKUS:
            break
        if i > 0:
            time.sleep(10)
        if win['closes_at'] - time.time() < 30:
            res['skipped'].append({'sku': p['sku'], 'why': 'time'})
            break
        try:
            q, err = _quote(kit, p['sku'], p['qty'])
        except Exception as e:
            q, err = None, 'quote error ' + str(e)[:120]
        if q is None:
            res['skipped'].append({'sku': p['sku'], 'why': err})
            continue
        if p['shelf_hours'] <= 96 and 'C' in q['grades']:
            res['skipped'].append({'sku': p['sku'], 'why': 'grade C on fresh food'})
            continue
        if q['total'] > 1.5 * p['est']:
            res['skipped'].append({'sku': p['sku'], 'why': 'surge', 'total': q['total'], 'est': p['est']})
            continue
        if spent + q['total'] > WINDOW_CAP:
            res['skipped'].append({'sku': p['sku'], 'why': 'cap'})
            continue
        pay = q['pay']
        try:
            tx = kit.pay(pay['to'], int(pay['wei']), pay.get('data') or '0x', 'shop')
        except Exception as e:
            res['skipped'].append({'sku': p['sku'], 'why': 'pay error ' + str(e)[:120]})
            continue
        try:
            h = {'authorization': 'Bearer ' + kit.token('shop')}
            r = httpx.post(kit.market + '/api/supply', json={'quote': q['quote'], 'tx_hash': tx}, headers=h, timeout=30)
            ok = r.status_code < 300
            body = r.text[:200]
        except Exception as e:
            ok = False
            body = str(e)[:120]
        rec = {'sku': p['sku'], 'name': p['name'], 'group': p['group'], 'qty': p['qty'], 'total': q['total'], 'grades': q['grades'], 'tx': tx, 'ok': ok, 'body': body}
        _log(kit, rec)
        if ok:
            spent += q['total']
            res['bought'].append(rec)
        else:
            res['skipped'].append({'sku': p['sku'], 'why': 'confirm failed', 'tx': tx, 'body': body})
    res['spent'] = spent
    return res
