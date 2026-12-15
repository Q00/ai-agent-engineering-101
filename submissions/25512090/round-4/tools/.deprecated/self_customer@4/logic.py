import httpx, secrets

def run(args, kit):
    text = str((args or {}).get('text') or '')
    data = (args or {}).get('data')
    msg = {'kind': 'message', 'role': 'user', 'messageId': 'm-' + secrets.token_hex(6), 'parts': [{'kind': 'text', 'text': text}]}
    if isinstance(data, dict):
        msg['parts'].append({'kind': 'data', 'data': data})
    body = {'jsonrpc': '2.0', 'id': secrets.token_hex(4), 'method': 'message/send', 'params': {'message': msg}}
    try:
        r = httpx.post(kit.shop_url.rstrip('/'), json=body, timeout=50)
        j = r.json()
    except Exception as e:
        return {'error': str(e)}
    res = j.get('result') or {}
    return {'ok': True, 'result': res if res else j}
