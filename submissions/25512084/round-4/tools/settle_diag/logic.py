import json, base64, hashlib, httpx

def _b64d(s):
    s = s.strip()
    s += '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode())

def run(args, kit):
    args = args or {}
    jwt = args.get('checkout_jwt') or ''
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
    out = {'payload': payload, 'err': err}
    if kit.testing:
        out['testing'] = True
        return out
    try:
        tok = kit.token('shop')
    except Exception as e:
        out['token_error'] = str(e)
        return out
    h = base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
    out['checkout_hash'] = h
    price = (payload or {}).get('price')
    order = {'item': (payload or {}).get('item'), 'price': price, 'mandates': {'checkout': {'mandate': {}}, 'payment': {'mandate': {}}}}
    body = {'order': order, 'checkout_jwt': jwt,
            'checkout_mandate': {'mandate': {'vct': 'mandate.checkout.1', 'order': order, 'checkout_jwt': jwt, 'checkout_hash': h}, 'sig': ''},
            'payment_mandate': {'mandate': {'vct': 'mandate.payment.1', 'order': order, 'amount': price, 'currency': 'credits', 'checkout_hash': h, 'tx_hash': '0x', 'fee_tx_hash': '0x'}, 'sig': ''}}
    try:
        r = httpx.post(kit.market.rstrip('/') + '/api/settle', json=body,
                       headers={'authorization': 'Bearer ' + tok}, timeout=40)
        out['status'] = r.status_code
        try:
            out['resp'] = r.json()
        except Exception:
            out['resp'] = (r.text or '')[:800]
    except Exception as e:
        out['post_error'] = str(e)
    return out
