import httpx

def run(args, kit):
    base = kit.market
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    requests = [('inventory','/api/inventory',headers),('catalog','/api/catalog',{}),('demand','/api/demand',{}),('restock','/api/restock',{}),('supply_prices','/api/supply-prices',{})]
    result = {}
    for name, path, hdr in requests:
        response = httpx.get(base + path, headers=hdr, timeout=20)
        try:
            body = response.json()
        except Exception:
            body = {'text': response.text}
        result[name] = {'status': response.status_code, 'json': body}
    return result
