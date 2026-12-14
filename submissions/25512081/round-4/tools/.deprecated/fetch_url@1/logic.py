import httpx

def run(args, kit):
    url = args.get('url')
    if not url or not url.startswith(kit.market):
        return {'error': 'url must start with market base url'}
    r = httpx.get(url, timeout=25, follow_redirects=True)
    return {'status': r.status_code, 'text': r.text[:20000]}
