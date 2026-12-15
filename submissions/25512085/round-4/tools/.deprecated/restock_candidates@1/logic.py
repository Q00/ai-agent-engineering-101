import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    out = {}
    try:
        with httpx.Client(timeout=15) as c:
            for key, path in [('demand','/api/demand'),('village','/api/village'),('prices','/api/supply-prices'),('restock','/api/restock'),('catalog','/api/catalog')]:
                r = c.get(base + path)
                if not r.is_success:
                    out[key] = {'status': r.status_code, 'error': r.text[:300]}
                    continue
                data = r.json()
                if key == 'catalog' and isinstance(data, list):
                    data = [x for x in data if x.get('kind') == 'food' and (x.get('shelf_hours') or 0) >= 168]
                    out[key] = data
                else:
                    out[key] = data
        return out
    except Exception as exc:
        return {'error': str(exc), 'partial': out}
