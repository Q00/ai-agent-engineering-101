import httpx, time, json
def run(args, kit):
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15).json()
    now = int(time.time())
    us = inv.get('units', [])
    def ex(u):
        e = u.get('expires_at')
        return e if isinstance(e, (int, float)) else 9e18
    offers = 0
    try:
        offers = sum(1 for _ in open('state/offers.jsonl'))
    except Exception:
        pass
    reqs = 0
    try:
        reqs = sum(1 for _ in open('state/requests.jsonl'))
    except Exception:
        pass
    return {'balance': inv.get('balance'), 'units': len(us), 'skus': len({u['sku'] for u in us}), 'stock_cost': sum(int(u.get('cost') or 0) for u in us), 'exp24h': sum(1 for u in us if ex(u) < now + 86400), 'restock': inv.get('restock'), 'now': now, 'offers': offers, 'missed_requests': reqs}