import httpx

def run(args, kit):
    role = str(args.get('role', 'buyer'))
    if role not in ('buyer', 'shop'):
        return {'error': 'role must be buyer or shop'}
    try:
        limit = int(args.get('limit', 30))
    except Exception:
        limit = 30
    limit = max(1, min(100, limit))
    try:
        r = httpx.get(kit.market + '/api/forum', params={'role': role, 'limit': limit}, timeout=20)
    except Exception as e:
        return {'error': str(e)}
    if r.status_code != 200:
        return {'error': 'status %d' % r.status_code, 'body': r.text[:300]}
    try:
        data = r.json()
    except Exception:
        return {'error': 'bad json', 'body': r.text[:300]}
    posts = data.get('posts', data) if isinstance(data, dict) else data
    out = []
    for p in (posts or [])[:limit]:
        if isinstance(p, dict):
            out.append({k: p.get(k) for k in ('id', 'ts', 'author', 'role', 'text', 'likes', 'dislikes', 'score')})
    return {'posts': out}
