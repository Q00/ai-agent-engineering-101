"""inventory_sales_check: every unit we hold (signed-in /api/inventory, as shop_snapshot) with the public ledger's
recent median settle price for the same SKU and grade (sealed sales show no price and are skipped). args {}."""
from collections import defaultdict

import httpx

PAGES = 12                     # at most 12 pages of 500 ledger rows; the last 1500 rows are kept


def fetch(kit, args):
    if kit.testing:
        return args.get('_inventory') or {'units': []}, args.get('_ledger') or []
    base = kit.market.rstrip('/')
    auth = {'authorization': 'Bearer ' + kit.token('shop')}
    with httpx.Client(timeout=12, follow_redirects=True) as c:
        r = c.get(base + '/api/inventory', headers=auth)
        if r.status_code != 200:
            raise RuntimeError('inventory HTTP %d' % r.status_code)
        inv = r.json()
        rows, after = [], 0
        for _ in range(PAGES):
            page = c.get(base + '/api/ledger', params={'after': after}).json()
            if not isinstance(page, list) or not page:
                break
            rows = (rows + page)[-1500:]
            after = page[-1]['seq']
            if len(page) < 500:
                break
    return inv, rows


def run(args, kit):
    try:
        inv, rows = fetch(kit, args)
    except Exception as e:
        return {'ok': False, 'error': '조회 실패(재고 0이 아님, shop_snapshot으로 다시 확인): ' + str(e)[:80]}
    prices = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict) or row.get('kind') != 'settle':
            continue
        d = row.get('data') or {}
        if d.get('sku') and d.get('grade') and isinstance(d.get('amount'), (int, float)):
            prices[(d['sku'], d['grade'])].append(d['amount'])
    items = []
    for u in inv.get('units') or []:
        if not isinstance(u, dict):
            continue
        vals = sorted(prices.get((u.get('sku'), u.get('grade')), []))
        items.append({'unit': u.get('unit'), 'sku': u.get('sku'), 'name': u.get('name'), 'grade': u.get('grade'),
                      'cost': u.get('cost'), 'expires_at': u.get('expires_at'),
                      'median_price': vals[len(vals) // 2] if vals else None, 'settles': len(vals)})
    return {'ok': True, 'balance': inv.get('balance'), 'restock': inv.get('restock'), 'count': len(items), 'items': items}
