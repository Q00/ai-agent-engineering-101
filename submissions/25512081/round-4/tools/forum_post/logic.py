import httpx

def run(args, kit):
    text = str(args.get('text') or '').strip()
    if not text:
        return {'ok': False, 'error': 'text required'}
    if len(text) > 2000:
        text = text[:2000]
    body = {'text': text}
    if args.get('thread'):
        body['thread'] = args['thread']
    refs = args.get('refs') or []
    if refs:
        body['refs'] = [int(r) for r in refs][:10]
    if kit.testing:
        return {'ok': True, 'dry_run': True, 'body': body}
    r = httpx.post(kit.market.rstrip('/') + '/api/forum', json=body,
                   headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    try:
        data = r.json()
    except Exception:
        data = r.text[:2000]
    return {'ok': r.status_code < 300, 'status': r.status_code, 'body': data}
