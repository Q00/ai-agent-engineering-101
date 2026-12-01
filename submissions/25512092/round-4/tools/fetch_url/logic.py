import httpx

def run(args, kit):
    url = args.get('url')
    if not url or not url.startswith(kit.market):
        return {'error': 'url must start with market base'}
    headers = {}
    try:
        headers['authorization'] = 'Bearer ' + kit.token('shop')
    except Exception:
        pass
    r = httpx.get(url, headers=headers, timeout=25, follow_redirects=True)
    return {'status': r.status_code, 'text': r.text[:20000]}
