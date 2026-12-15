import httpx

def run(args, kit):
    card = httpx.get(args['card_url'], timeout=20).json()
    endpoint = card.get('url') or card.get('endpoint')
    body = {'jsonrpc': '2.0', 'id': 'loan-sungjinho-1', 'method': 'message/send', 'params': {'message': {'role': 'user', 'messageId': 'loan-sungjinho-1', 'parts': [{'kind': 'text', 'text': args['text']}]}}}
    r = httpx.post(endpoint, json=body, timeout=30)
    return {'endpoint': endpoint, 'status': r.status_code, 'reply': r.text[:1000]}
