import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    out = {}
    try:
        with httpx.Client(timeout=15) as c:
            for key, path, auth in [('restock','/api/restock',False),('inventory','/api/inventory',True),('demand','/api/demand',False),('prices','/api/supply-prices',False),('catalog','/api/catalog',False)]:
                r = c.get(base + path, headers=headers if auth else None)
                if not r.is_success:
                    out[key] = {'status': r.status_code, 'error': r.text[:200]}
                    continue
                data = r.json()
                if key == 'inventory':
                    out[key] = {k:data.get(k) for k in ('balance','storage_due_with_next_lot','restock','surge','units')}
                elif key == 'catalog':
                    if isinstance(data, list):
                        out[key] = [x for x in data if x.get('kind') == 'food' and 168 <= (x.get('shelf_hours') or 0) <= 720][:12]
                    else:
                        out[key] = data
                elif key == 'demand':
                    rows = data if isinstance(data, list) else data.get('demand', [])
                    out[key] = [x for x in rows if x.get('kind') == 'food' and (x.get('shelf_hours') or 0) >= 168][:12]
                elif key == 'prices':
                    out[key] = data
                else:
                    out[key] = data
        return out
    except Exception as exc:
        return {'error': str(exc), 'partial': out}
