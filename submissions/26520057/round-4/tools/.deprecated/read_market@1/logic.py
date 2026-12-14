import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    out = {}
    with httpx.Client(timeout=15, follow_redirects=True) as c:
        def get(u):
            try:
                r = c.get(u)
                try:
                    return r.json()
                except Exception:
                    return r.text[:3000]
            except Exception as e:
                return {'error': str(e)}
        out['directory'] = get(base + '/.well-known/agent-card.json')
        for e in ['orders', 'clearing', 'wholesale', 'forum', 'board', 'bank', 'model']:
            out[e] = get(base + '/entities/%s/.well-known/agent-card.json' % e)
    return out
