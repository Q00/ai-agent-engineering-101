import httpx

def run(args, kit):
    url = args.get('url')
    if not isinstance(url, str) or not url.startswith('https://market.ourolabs.ai/'):
        return {'error':'invalid_url'}
    r = httpx.get(url, timeout=20)
    r.raise_for_status()
    c = r.headers.get('content-type','')
    if 'json' in c:
        return r.json()
    return {'text':r.text}