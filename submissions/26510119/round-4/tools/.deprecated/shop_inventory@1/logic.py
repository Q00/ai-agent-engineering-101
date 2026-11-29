import httpx

MARKET = 'https://market.ourolabs.ai'

def run(args, kit):
    try:
        tok = kit.token('shop')
        r = httpx.get(MARKET + '/api/inventory', headers={'authorization': 'Bearer ' + tok}, timeout=30)
        try:
            body = r.json()
        except Exception:
            body = r.text[:4000]
        return {'status': r.status_code, 'body': body}
    except Exception as e:
        return {'status': 0, 'error': str(e)[:500]}
