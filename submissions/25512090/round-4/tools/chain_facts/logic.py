import httpx

def run(args, kit):
    url = kit.market.rstrip('/') + '/api/chain'
    try:
        r = httpx.get(url, timeout=20)
    except Exception as e:
        return {'error': str(e)}
    try:
        chain = r.json()
    except Exception:
        chain = {'text': r.text[:2000]}
    return {'status': r.status_code, 'chain': chain}
