import httpx

def run(args, kit):
    text = str(args.get('text', '')).strip()
    if not text:
        return {'error': 'text required'}
    body = {'text': text}
    if args.get('thread'):
        body['thread'] = args['thread']
    if args.get('refs'):
        body['refs'] = args['refs']
    if kit.testing:
        return {'ok': True, 'dry_run': True, 'body': body}
    tok = kit.token('shop')
    r = httpx.post(kit.market.rstrip('/') + '/api/forum', json=body, headers={'authorization': 'Bearer ' + tok}, timeout=30)
    try:
        data = r.json()
    except Exception:
        data = {'text': r.text[:500]}
    return {'status': r.status_code, 'data': data}
