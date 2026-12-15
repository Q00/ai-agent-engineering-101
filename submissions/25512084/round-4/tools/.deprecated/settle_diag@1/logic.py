import json, base64, httpx

def _b64d(s):
    s = s.strip()
    s += '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode())

def run(args, kit):
    jwt = (args or {}).get('checkout_jwt') or ''
    parts = jwt.split('.')
    payload = None
    err = None
    if len(parts) == 3:
        try:
            payload = json.loads(_b64d(parts[1]))
        except Exception as e:
            err = 'payload decode: %s' % e
    else:
        err = 'not a jwt: %d parts' % len(parts)
    if kit.testing:
        return {'ok': True, 'testing': True, 'payload': payload, 'err': err}
    body = {'order': {}, 'checkout_jwt': jwt,
            'checkout_mandate': {'mandate': {}, 'sig': ''},
            'payment_mandate': {'mandate': {}, 'sig': ''}}
    out = {'payload': payload, 'err': err}
    try:
        r = httpx.post(kit.market.rstrip('/') + '/api/settle', json=body, timeout=30)
        out['status'] = r.status_code
        try:
            out['resp'] = r.json()
        except Exception:
            out['resp'] = r.text[:800]
    except Exception as e:
        out['post_error'] = str(e)
    return out
