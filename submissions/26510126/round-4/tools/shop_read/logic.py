import httpx


def run(args, kit):
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    skus = set(args.get('skus', []))
    results = {}
    for path in args['paths']:
        if not path.startswith('/api/'):
            raise ValueError('Expected a market API path')
        response = httpx.get(kit.market + path, headers=headers, timeout=25)
        try:
            data = response.json()
        except ValueError:
            data = response.text
        if skus and path == '/api/inventory' and response.status_code == 200:
            data['units'] = [unit for unit in data['units'] if unit['sku'] in skus]
        results[path] = {'status': response.status_code, 'data': data}
    return results