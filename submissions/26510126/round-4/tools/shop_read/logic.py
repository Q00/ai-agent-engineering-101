import httpx
import unicodedata
from urllib.parse import urlsplit


def normalized(value):
    return ''.join(unicodedata.normalize('NFKC', value).casefold().split())


def matches(row, terms):
    return any(term in normalized(row.get(field) or '') for field in ('name', 'category', 'sku') for term in terms)


def run(args, kit):
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    skus = set(args.get('skus', []))
    terms = [normalized(term) for term in args.get('terms', []) if term.strip()]
    limit = int(args.get('limit', 10))
    if not 1 <= limit <= 50:
        raise ValueError('limit must be between 1 and 50')
    results = {}
    for path in args['paths']:
        if not path.startswith('/api/'):
            raise ValueError('Expected a market API path')
        response = httpx.get(kit.market + path, headers=headers, timeout=25)
        try:
            data = response.json()
        except ValueError:
            data = response.text
        endpoint = urlsplit(path).path
        if response.status_code == 200 and endpoint == '/api/inventory':
            if skus:
                data['units'] = [unit for unit in data['units'] if unit['sku'] in skus]
            if terms:
                data['units'] = [unit for unit in data['units'] if matches(unit, terms)][:limit]
        if response.status_code == 200 and endpoint == '/api/catalog' and terms:
            if isinstance(data, list):
                data = [row for row in data if matches(row, terms)][:limit]
            elif isinstance(data, dict):
                for key in ('items', 'catalog', 'skus', 'products', 'goods'):
                    if isinstance(data.get(key), list):
                        data = [row for row in data[key] if matches(row, terms)][:limit]
                        break
                else:
                    raise ValueError('Unexpected catalog response structure')
        if response.status_code == 200 and endpoint == '/api/ledger' and args.get('own_settlements'):
            shop_url = kit.shop_url.rstrip('/')
            shop_ids = {kit.name, shop_url, shop_url + '/.well-known/agent-card.json'}
            matches_in_page = []
            for row in data:
                details = row.get('data', {})
                if row.get('kind') == 'settle' and (details.get('shop') or '').rstrip('/') in shop_ids:
                    matches_in_page.append({'seq': row['seq'], 'ts': row['ts'], **{key: details[key] for key in ('sku', 'amount', 'grade', 'sealed') if key in details}})
            data = {'scanned_through': data[-1]['seq'] if data else None, 'settlements': matches_in_page[-limit:]}
        results[path] = {'status': response.status_code, 'data': data}
    return results