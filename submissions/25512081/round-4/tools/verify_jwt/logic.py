import base64, json

def _b(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))

def run(args, kit):
    jwt = str(args.get('jwt') or '')
    shop = kit.address('shop')
    try:
        h, p, s = jwt.split('.')
        header = json.loads(_b(h))
        payload = json.loads(_b(p))
    except Exception as e:
        return {'status': 'bad', 'error': 'parse: ' + str(e), 'shop': shop}
    try:
        from eth_account import Account
        from eth_account.messages import encode_defunct
    except ImportError:
        return {'status': 'unavailable', 'shop': shop, 'header': header, 'payload_keys': sorted(payload.keys())}
    try:
        rec = Account.recover_message(encode_defunct(text=h + '.' + p), signature=_b(s))
    except Exception as e:
        return {'status': 'bad', 'error': 'recover: ' + str(e), 'shop': shop, 'header': header}
    return {'status': 'ok' if rec.lower() == shop.lower() else 'bad', 'recovered': rec, 'shop': shop, 'header': header, 'payload_keys': sorted(payload.keys())}
