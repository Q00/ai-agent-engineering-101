import httpx

def _endpoint(card):
    for k in ('url', 'endpoint', 'a2a_url', 'a2a_endpoint'):
        v = card.get(k)
        if isinstance(v, str) and v:
            return v
    for k in ('interfaces', 'supportedInterfaces', 'additionalInterfaces'):
        for it in card.get(k) or []:
            if isinstance(it, dict) and isinstance(it.get('url'), str):
                return it['url']
    ep = card.get('endpoints')
    if isinstance(ep, dict):
        for v in ep.values():
            if isinstance(v, str):
                return v
    return None

def run(args, kit):
    card = httpx.get(args['card_url'], timeout=20).json()
    endpoint = _endpoint(card)
    if not endpoint:
        return {'error': 'no endpoint in card', 'card_keys': list(card.keys())[:30]}
    body = {'jsonrpc': '2.0', 'id': 'loan-sungjinho-3', 'method': 'message/send', 'params': {'message': {'role': 'user', 'messageId': 'loan-sungjinho-3', 'parts': [{'kind': 'text', 'text': args['text']}]}}}
    r = httpx.post(endpoint, json=body, timeout=30)
    return {'endpoint': endpoint, 'status': r.status_code, 'reply': r.text[:1000]}
