import httpx

def run(args, kit):
    url = kit.market.rstrip('/') + '/entities/bank/.well-known/agent-card.json'
    try:
        r = httpx.get(url, timeout=20)
    except Exception as e:
        return {'error': str(e)}
    try:
        card = r.json()
    except Exception:
        card = {'text': r.text[:2000]}
    return {'status': r.status_code, 'card': card}
