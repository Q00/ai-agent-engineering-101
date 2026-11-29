import httpx

BASE = 'https://market.ourolabs.ai'

def run(args, kit):
    path = str(args.get('path', '')).strip()
    if path.startswith('https://market.ourolabs.ai'):
        url = path
    else:
        url = BASE + '/' + path.lstrip('/')
    r = httpx.get(url, timeout=30, follow_redirects=True)
    body = r.text[:60000]
    return {'status': r.status_code, 'url': url, 'body': body}
