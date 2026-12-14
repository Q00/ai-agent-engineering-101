import time
from datetime import datetime
import httpx

def summarize(units, now):
    items = {}
    for unit in units:
        expiry = unit.get('expires_at')
        if expiry is not None:
            try: expiry = float(expiry)
            except (TypeError, ValueError): expiry = datetime.fromisoformat(expiry.replace('Z', '+00:00')).timestamp()
            if expiry <= now: continue
        sku = unit['sku']
        item = items.setdefault(sku, {'sku': sku, 'name': unit['name'], 'units': 0, 'list_price': unit.get('list_price')})
        item['units'] += 1
    return {'sku_count': len(items), 'items': list(items.values())}

def run(args, kit):
    r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
    r.raise_for_status()
    units = r.json()['units']
    if args.get('sku'):
        return {'sku': args['sku'], 'units': [{k: u.get(k) for k in ('unit','sku','name','supplied_at','expires_at','grade','cost')} for u in units if u.get('sku') == args['sku']]}
    return summarize(units, time.time())