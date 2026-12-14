import httpx

def run(args, kit):
    url = args.get('url') or ''
    if not url.startswith(kit.market):
        return {'error': 'only market host urls'}
    r = httpx.get(url, timeout=40)
    t = r.text
    find = args.get('find')
    if find:
        hits = []
        i = t.find(find)
        n = 0
        while i != -1:
            n += 1
            if len(hits) < 20:
                hits.append({'at': i, 'snippet': t[max(0, i - 200):i + 400]})
            i = t.find(find, i + 1)
        return {'status': r.status_code, 'length': len(t), 'count': n, 'hits': hits}
    off = int(args.get('offset') or 0)
    return {'status': r.status_code, 'length': len(t), 'offset': off, 'text': t[off:off + 20000]}
