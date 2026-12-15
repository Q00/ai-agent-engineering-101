import httpx

def run(args, kit):
    try:
        lim = int(args.get('limit') or 20)
        lim = max(1, min(100, lim))
        r = httpx.get(kit.market.rstrip('/') + '/api/forum', params={'role': 'shop', 'limit': lim}, timeout=20)
        if r.status_code != 200:
            return {'error': 'status ' + str(r.status_code)}
        body = r.json()
        posts = body if isinstance(body, list) else (body.get('posts') if isinstance(body, dict) else None)
        if not isinstance(posts, list):
            return {'error': 'unexpected body'}
        keep = ['id', 'ts', 'author', 'role', 'text', 'likes', 'dislikes', 'score']
        return {'posts': [{k: p.get(k) for k in keep} for p in posts if isinstance(p, dict)]}
    except Exception as e:
        return {'error': str(e)}
