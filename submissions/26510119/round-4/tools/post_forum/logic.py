import httpx

def run(args, kit):
    text = str(args.get('text', '')).strip()
    if not text:
        return {'ok': False, 'error': 'empty text'}
    if len(text) > 2000:
        return {'ok': False, 'error': 'text too long'}
    if kit.testing:
        return {'ok': True, 'skipped': 'testing'}
    body = {'text': text}
    if args.get('thread') is not None:
        body['thread'] = args['thread']
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.post(kit.market + '/api/forum', json=body, headers=headers, timeout=20)
    try:
        data = r.json()
    except Exception:
        data = {'raw': r.text[:500]}
    return {'ok': r.status_code < 300, 'status': r.status_code, 'body': data}
