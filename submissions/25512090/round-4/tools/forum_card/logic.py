import httpx

def run(args, kit):
    try:
        r = httpx.get(kit.market.rstrip('/') + '/entities/forum/.well-known/agent-card.json', timeout=20)
        if r.status_code == 200:
            return {'status': 200, 'card': r.json()}
        return {'status': r.status_code, 'card': r.text[:500]}
    except Exception as e:
        return {'error': str(e)}
