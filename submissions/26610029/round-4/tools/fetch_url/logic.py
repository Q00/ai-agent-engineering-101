import httpx

def run(args, kit):
    url = args.get('url') or ''
    if not url.startswith('https://market.ourolabs.ai/'):
        return {'error': 'only market.ourolabs.ai urls allowed'}
    r = httpx.get(url, timeout=25, follow_redirects=True)
    return {'status': r.status_code, 'text': r.text[:6000]}
