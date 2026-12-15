import httpx

def run(args, kit):
    text = str(args.get('text', ''))[:2000]
    body = {'text': text}
    if args.get('thread'):
        body['thread'] = args['thread']
    if kit.testing:
        return {'status': 0, 'note': 'test only', 'body': body}
    r = httpx.post(kit.market + '/api/forum', json=body, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    return {'status': r.status_code, 'text': r.text[:2000]}
