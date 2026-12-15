import httpx
from urllib.parse import urlsplit

def run(args, kit):
    path = args.get('path', '/entities/orders/.well-known/agent-card.json')
    if not isinstance(path, str) or not path.startswith('/') or path.startswith('//') or urlsplit(path).netloc:
        return {'error': 'invalid_path', 'message': '시장 내부의 상대 경로만 사용할 수 있습니다.'}
    route = urlsplit(path).path.rstrip('/')
    if route in ('/api/orders', '/api/results'):
        return {'error': 'buyer_post_only', 'status': None, 'message': '이 경로는 구매자 전용 POST입니다. 상점 조회 도구에서는 호출하지 않습니다.'}
    r = httpx.get(kit.market + path, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    result = {'status': r.status_code, 'text': r.text[:20000]}
    if r.status_code == 405:
        result['error'] = 'method_not_allowed'
        result['allow'] = r.headers.get('allow', '')
        result['message'] = 'GET이 허용되지 않는 경로입니다. 해당 엔터티 카드에서 메서드와 권한을 확인하세요.'
    return result
