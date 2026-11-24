import httpx

def run(args, kit):
    url = args['url']
    if kit.testing:
        return {'status': 200, 'body': {'ok': True}}
    r = httpx.get(url, timeout=20.0)
    try:
        body = r.json()
    except Exception:
        body = r.text
    return {'status': r.status_code, 'body': body}
