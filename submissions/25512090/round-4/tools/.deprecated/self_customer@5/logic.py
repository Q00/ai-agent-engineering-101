import uuid
import httpx

def run(args, kit):
    text = args.get('text', '')
    data = args.get('data')
    parts = [{'kind': 'text', 'text': text}]
    if data is not None:
        parts.append({'kind': 'data', 'data': data})
    body = {
        'jsonrpc': '2.0',
        'id': str(uuid.uuid4()),
        'method': 'message/send',
        'params': {'message': {'kind': 'message', 'messageId': str(uuid.uuid4()), 'role': 'user', 'parts': parts}},
    }
    try:
        r = httpx.post(kit.shop_url, json=body, timeout=60)
        j = r.json()
    except Exception as e:
        return {'error': str(e)}
    if 'error' in j:
        return {'error': j['error']}
    res = j.get('result', {})
    reply_text = ''
    reply_data = None
    msg = res.get('status', {}).get('message') or res.get('message') or {}
    for p in msg.get('parts', []):
        if p.get('kind') == 'text' and not reply_text:
            reply_text = p.get('text', '')
        if p.get('kind') == 'data' and reply_data is None:
            reply_data = p.get('data')
    return {'reply': reply_text, 'data': reply_data, 'state': res.get('status', {}).get('state')}
