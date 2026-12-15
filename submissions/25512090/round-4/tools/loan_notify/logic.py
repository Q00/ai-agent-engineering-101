import httpx, uuid

def run(args, kit):
    text = args['text']
    card_url = args.get('card_url') or 'https://market.ourolabs.ai/shop/golmok/.well-known/agent-card.json'
    if kit.testing:
        return {'dry_run': True, 'text': text, 'card_url': card_url}
    with httpx.Client(timeout=30) as c:
        card = c.get(card_url).json()
        endpoint = card.get('url') or card_url.rsplit('/.well-known', 1)[0]
        body = {'jsonrpc': '2.0', 'id': str(uuid.uuid4()), 'method': 'message/send', 'params': {'message': {'kind': 'message', 'messageId': str(uuid.uuid4()), 'role': 'user', 'parts': [{'kind': 'text', 'text': text}]}}}
        r = c.post(endpoint, json=body)
    return {'endpoint': endpoint, 'status': r.status_code, 'reply': r.text[:2000]}
