import json, time
import httpx

def run(args, kit):
    text = str(args.get('text', ''))
    parts = [{'kind': 'text', 'text': text}]
    if args.get('data'):
        parts.append({'kind': 'data', 'data': args['data']})
    body = {
        'jsonrpc': '2.0',
        'id': str(int(time.time() * 1000)),
        'method': 'message/send',
        'params': {'message': {
            'role': 'user',
            'messageId': 'm-' + str(int(time.time() * 1000)),
            'parts': parts,
        }},
    }
    try:
        r = httpx.post(kit.shop_url.rstrip('/') + '/', json=body, timeout=80)
        out = r.json()
    except Exception as e:
        return {'error': 'request failed: ' + str(e)[:300]}
    if 'error' in out:
        return {'error': out['error']}
    res = out.get('result', {})
    reply_text = ''
    reply_data = None
    msg = res.get('status', {}).get('message') or res.get('message') or {}
    for p in msg.get('parts', []):
        if p.get('kind') == 'text':
            reply_text += p.get('text', '')
        elif p.get('kind') == 'data':
            reply_data = p.get('data')
    return {'reply': reply_text, 'data': reply_data, 'state': res.get('status', {}).get('state')}
