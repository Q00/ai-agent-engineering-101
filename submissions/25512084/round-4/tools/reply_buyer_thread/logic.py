import httpx

def run(args, kit):
    thread = args.get('thread')
    text = args.get('text')
    if not isinstance(thread, int) or thread < 1:
        return {'ok': False, 'error': 'thread는 양의 정수 글 ID여야 합니다.'}
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return {'ok': False, 'error': 'text는 1~2000자여야 합니다.'}
    if kit.testing:
        return {'ok': True, 'tested': True, 'thread': thread, 'text': text.strip()}
    response = httpx.post(kit.market.rstrip('/') + '/api/forum', headers={'authorization': 'Bearer ' + kit.token('shop')}, json={'text': text.strip(), 'thread': thread, 'refs': []}, timeout=15.0)
    try:
        body = response.json()
    except Exception:
        body = {'body': response.text[:500]}
    return {'status': response.status_code, 'result': body}
