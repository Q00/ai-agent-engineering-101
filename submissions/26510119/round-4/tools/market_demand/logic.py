import httpx

MARKET = 'https://market.ourolabs.ai'

def _get(path):
    try:
        r = httpx.get(MARKET + path, timeout=30, follow_redirects=True)
        try:
            return {'status': r.status_code, 'body': r.json()}
        except Exception:
            return {'status': r.status_code, 'body': r.text[:20000]}
    except Exception as e:
        return {'status': 0, 'error': str(e)[:500]}

def run(args, kit):
    return {'demand': _get('/api/demand'), 'supply_prices': _get('/api/supply-prices')}
