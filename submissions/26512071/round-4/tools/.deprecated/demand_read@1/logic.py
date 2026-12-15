import httpx

def run(args, kit):
    if not isinstance(args, dict):
        return {'error': 'invalid_args'}
    mode = args.get('mode')
    if mode == 'post':
        pid = args.get('post_id')
        if type(pid) not in (int, str):
            return {'error': 'invalid_post_id'}
        r = httpx.get(kit.market + '/api/forum', params={'role': 'buyer', 'limit': 100}, headers={'authorization': 'Bearer ' + kit.token('buyer')}, timeout=20)
        r.raise_for_status()
        data = r.json()
        rows = data if isinstance(data, list) else data.get('posts') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return {'error': 'unexpected_response'}
        found = [p for p in rows if isinstance(p, dict) and type(p.get('id')) is type(pid) and p.get('id') == pid]
        if len(found) != 1:
            return {'post': None, 'error': 'not_found' if not found else 'duplicate_id'}
        post = dict(found[0])
        truncated = False
        for field in ('text', 'body'):
            if isinstance(post.get(field), str) and len(post[field]) > 4000:
                post[field] = post[field][:4000]
                truncated = True
        return {'post': post, 'truncated': truncated}
    if mode == 'catalog':
        query = args.get('query')
        if not isinstance(query, list) or len(query) > 5 or any(not isinstance(t, str) or not t for t in query):
            return {'error': 'invalid_query'}
        r = httpx.get(kit.market + '/api/catalog', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        r.raise_for_status()
        data = r.json()
        rows = data if isinstance(data, list) else data.get('items', data.get('products')) if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return {'error': 'unexpected_response'}
        fields = ('sku', 'name', 'kind', 'list_price', 'category')
        matches = [p for p in rows if isinstance(p, dict) and any(t.casefold() in str(p.get(f, '')).casefold() for t in query for f in ('name', 'category', 'sku'))]
        return {'items': [{f: p.get(f) for f in fields} for p in matches[:5]], 'total_matches': len(matches), 'truncated': len(matches) > 5}
    return {'error': 'invalid_mode'}
