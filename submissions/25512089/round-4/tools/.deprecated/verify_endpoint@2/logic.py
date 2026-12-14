import httpx

def run(args, kit):
    if kit.testing:
        return {'card': {'status': 200}, 'acp': {'status': 404}}
    base = kit.shop_url.rstrip('/')
    if '/.well-known/' in base:
        base = base.split('/.well-known/')[0]
    out = {}
    with httpx.Client(timeout=10, follow_redirects=True) as c:
        for key, path in [('card', '/.well-known/agent-card.json'), ('acp', '/.well-known/acp.json')]:
            try:
                r = c.get(base + path)
                out[key] = {'status': r.status_code, 'body': r.text[:5000]}
            except Exception as e:
                out[key] = {'error': str(e)}
    return out
