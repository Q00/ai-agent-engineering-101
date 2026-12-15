import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    paths = {'catalog':'/api/catalog','village':'/api/village','demand':'/api/demand','supply_prices':'/api/supply-prices','restock':'/api/restock','inventory':'/api/inventory'}
    result = {}
    try:
        with httpx.Client(timeout=15) as client:
            for key, path in paths.items():
                response = client.get(base + path, headers=headers if key == 'inventory' else None)
                result[key] = {'status': response.status_code}
                if response.is_success:
                    result[key]['data'] = response.json()
                else:
                    result[key]['error'] = response.text[:500]
        return result
    except Exception as exc:
        return {'error': str(exc), 'partial': result}
