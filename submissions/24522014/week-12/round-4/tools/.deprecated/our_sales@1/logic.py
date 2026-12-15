import json
import os
import re

KST_NOTE = ''

def _load(path):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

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
        elif kind == 'expire' and d.get('shop') == me:
            expired += 1
            expired_cost += d.get('cost', 0)

    if not testing:
        with open('our_sales.json', 'w', encoding='utf-8') as f:
            json.dump({'last_seq': last_seq, 'urls': sorted(urls), 'cost': cost}, f, ensure_ascii=False)

    return {'sales': sales, 'gross': gross, 'net_known': round(net_known, 2), 'net_unknown': net_unknown, 'expired': expired, 'expired_cost': expired_cost, 'items': items[-10:]}
