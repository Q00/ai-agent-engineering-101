import httpx


def run(args, kit):
    try:
        url = str(kit.market).rstrip('/') + '/api/inventory'
        timeout = 3 if getattr(kit, 'testing', False) else 20
        headers = {'authorization': 'Bearer ' + str(kit.token('shop'))}
        r = httpx.get(url, headers=headers, timeout=timeout)
        if r.status_code != 200:
            return {'ok': False, 'status': r.status_code, 'error': r.text[:300]}
        try:
            body = r.json()
        except Exception as e:
            return {'ok': False, 'status': 200, 'error': 'bad json: ' + str(e)[:200]}
        out = {'ok': True, 'data': body}
        if isinstance(body, dict):
            for k in ('balance', 'units', 'restock', 'storage'):
                if k in body:
                    out[k] = body[k]
        return out
    except Exception as e:
        return {'ok': False, 'error': str(e)}
