import httpx, uuid

def run(args, kit):
    card_url = args['card_url']
    text = args['text']
    c = httpx.get(card_url, timeout=20).json()
    ep = c.get('url') or card_url.rsplit('/.well-known/', 1)[0]
    body = {'jsonrpc': '2.0', 'id': str(uuid.uuid4()), 'method': 'message/send', 'params': {'message': {'kind': 'message', 'messageId': str(uuid.uuid4()), 'role': 'user', 'parts': [{'kind': 'text', 'text': text}]}}}
    r = httpx.post(ep, json=body, timeout=60)
    return {'endpoint': ep, 'status': r.status_code, 'reply': r.text[:2000]}
