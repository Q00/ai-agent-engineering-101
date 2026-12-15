import httpx, uuid

def run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    endpoint = kit.shop_url.rstrip('/')
    parts = [{'kind': 'text', 'text': text}]
    if data:
        parts.append({'kind': 'data', 'data': data})
    body = {'jsonrpc': '2.0', 'id': str(uuid.uuid4()), 'method': 'message/send', 'params': {'message': {'role': 'user', 'messageId': str(uuid.uuid4()), 'parts': parts, 'metadata': {'from': '테스트고객'}}}}
    r = httpx.post(endpoint, json=body, timeout=60)
    try:
        return {'status': r.status_code, 'response': r.json()}
    except Exception:
        return {'status': r.status_code, 'text': r.text[:2000]}
