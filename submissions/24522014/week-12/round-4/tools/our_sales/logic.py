import json
import os
import re

KST_NOTE = ''
WTY = {'G0667d440': 72, 'G000f6cda': 72}   # warranty items (v4-v6): their broken sales are refunded by warranty_refund
WINDOW = 72   # v7 (owner 2026-12-05 '다른 것들도 자동 환불 되게 고쳐줘'): any of our sales that broke within 72 h is due


def _hours(b):
    try:
        return float(b.get('hours_after_sale'))
    except (TypeError, ValueError):
        return 1e9

def _load(path):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def _unseal(kit, rows, ours, fake=None, kind=lambda r: r.get('kind')):
    """Our own sealed settles get their data back from GET /api/ledger/sealed (our shop token); kept in our_sealed.json."""
    ours = {str(u).rstrip('/') for u in ours if u}
    try:
        C = dict(fake) if fake is not None else json.load(open('our_sealed.json', encoding='utf-8'))
    except Exception:
        C = {}
    new = False
    for r in rows:
        d = r.get('data') or {}
        if kind(r) != 'settle' or not d.get('sealed') or str(d.get('shop', '')).rstrip('/') not in ours:
            continue
        k = str(r.get('seq'))
        if k not in C and fake is None:
            try:
                import httpx
                x = httpx.get(kit.market + '/api/ledger/sealed', params={'seq': r.get('seq')}, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15).json()
                x = x[0] if isinstance(x, list) and x else x
                if isinstance(x, dict) and isinstance(x.get('data'), dict):
                    C[k] = x['data']; new = True
            except Exception:
                pass
        if k in C:
            r['data'] = dict(C[k], shop=d.get('shop'), opened=True)
    if new and fake is None:
        with open('our_sealed.json', 'w', encoding='utf-8') as f:
            json.dump(C, f, ensure_ascii=False)
    return rows

def run(args, kit):
    testing = getattr(kit, 'testing', False)
    me = kit.name
    state = {}
    if not testing:
        state = _load('our_sales.json') or {}
    review = _load('review.json') or {}
    start_seq = review.get('start_seq', 0)
    last_seq = state.get('last_seq', start_seq)
    urls = set(state.get('urls', [])) | set(review.get('our_urls', []))
    if kit.shop_url:
        urls.add(kit.shop_url.rstrip('/'))
    cost = dict(state.get('cost', {}))
    rows = []
    if testing:
        rows = list(args.get('test_rows', []))
    else:
        import httpx
        after = last_seq
        while True:
            r = httpx.get(kit.market + '/api/ledger', params={'after': after, 'limit': 500}, timeout=30)
            r.raise_for_status()
            data = r.json()
            lines = data.get('rows', data) if isinstance(data, dict) else data
            if not lines:
                break
            rows.extend(lines)
            last = lines[-1].get('seq', after)
            if len(lines) < 500:
                after = last
                break
            after = last
        last_seq = after

    # 1st pass: learn our URLs and supply costs
    for row in rows:
        d = row.get('data', {}) or {}
        if row.get('kind') == 'join' and d.get('name') == me and d.get('url'):
            urls.add(str(d['url']).rstrip('/'))
    _unseal(kit, rows, urls, args.get('test_sealed') if testing else None)
    for row in rows:
        d = row.get('data', {}) or {}
        if row.get('kind') == 'supply' and d.get('shop') == me:
            units = d.get('units') or []
            qty = d.get('qty') or len(units)
            if units and qty:
                each = d.get('total', 0) / qty
                for u in units:
                    cost[str(u)] = each

    sales = 0
    gross = 0
    net_known = 0
    net_unknown = 0
    expired = 0
    expired_cost = 0
    items = []
    buys = {}
    broken = []
    sold = {}
    for row in rows:
        kind = row.get('kind')
        d = row.get('data', {}) or {}
        if kind == 'settle':
            shop = str(d.get('shop', '')).rstrip('/')
            if shop and shop in urls:
                amount = d.get('amount', 0)
                sales += 1
                gross += amount
                unit = d.get('unit')
                if unit is not None and str(unit) in cost:
                    net_known += amount * 0.99 - 210 - cost[str(unit)]
                else:
                    net_unknown += amount
                items.append([d.get('sku'), amount])
                if d.get('order'):
                    sold[d['order']] = d
                if d.get('buyer'):
                    buys.setdefault(str(d['buyer']), []).append([int(row.get('ts') or 0), d.get('sku'), str(d.get('name') or '')[:16], amount, d.get('grade')])
        elif kind == 'broken' and str(d.get('shop', '')).rstrip('/') in urls and d.get('order'):
            broken.append({'order': d['order'], 'seq': row.get('seq'), 'ts': row.get('ts'), 'hours_after_sale': d.get('hours_after_sale'), 'item': d.get('item')})
        elif kind == 'expire' and d.get('shop') == me:
            expired += 1
            expired_cost += d.get('cost', 0)

    allb = list(args.get('test_broken_rec', [])) if testing else (_load('our_broken.json') or [])
    known = {b.get('order') for b in allb}
    allb = (allb + [b for b in broken if b['order'] not in known])[-200:]
    rec = (args.get('test_our_sealed', {}) if testing else (_load('our_sealed.json') or {}))
    for v in (rec.values() if isinstance(rec, dict) else []):
        if isinstance(v, dict) and v.get('order') and v['order'] not in sold:
            sold[v['order']] = v
    done = ((args.get('test_refunded', {}) if testing else (_load('warranty_refund.json') or {})).get('done') or {})
    cdone = ((args.get('test_crefunded', {}) if testing else (_load('change_refund.json') or {})).get('done') or {})
    due = [b['order'] for b in allb if b['order'] not in done and b['order'] not in cdone and sold.get(b['order']) and _hours(b) <= WINDOW]
    if not testing:
        if broken:
            with open('our_broken.json', 'w', encoding='utf-8') as f:
                json.dump(allb, f, ensure_ascii=False)
        with open('our_sales.json', 'w', encoding='utf-8') as f:
            json.dump({'last_seq': last_seq, 'urls': sorted(urls), 'cost': cost}, f, ensure_ascii=False)
        if buys:
            cb = _load('customer_buys.json') or {}
            for b, v in buys.items():
                cb[b] = (cb.get(b, []) + v)[-20:]
            with open('customer_buys.json', 'w', encoding='utf-8') as f:
                json.dump(cb, f, ensure_ascii=False)

    return {'sales': sales, 'gross': gross, 'net_known': round(net_known, 2), 'net_unknown': net_unknown, 'expired': expired, 'expired_cost': expired_cost, 'items': items[-10:], 'buyers': {b: len(v) for b, v in buys.items()}, 'broken': [b['order'] for b in broken], 'warranty_due': due}
