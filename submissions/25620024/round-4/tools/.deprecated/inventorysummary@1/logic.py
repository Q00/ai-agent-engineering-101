import time
from datetime import datetime
import httpx


def summarize(units, now):
    items = {}
    for unit in units:
        expiry = unit.get('expires_at')
        if expiry is not None:
            try:
                expiry = float(expiry)
            except (TypeError, ValueError):
                expiry = datetime.fromisoformat(expiry.replace('Z', '+00:00')).timestamp()
            if expiry <= now:
                continue
        sku = unit['sku']
        item = items.setdefault(sku, {'sku': sku, 'name': unit['name'], 'units': 0, 'list_price': unit.get('list_price')})
        item['units'] += 1
    return {'sku_count': len(items), 'items': list(items.values())}


def run(args, kit):
    response = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
    response.raise_for_status()
    return summarize(response.json()['units'], time.time())