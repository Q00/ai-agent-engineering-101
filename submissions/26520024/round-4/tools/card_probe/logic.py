import json
import httpx

MSG = {'jsonrpc': '2.0', 'id': 'p', 'method': 'message/send', 'params': {'message': {'role': 'user', 'messageId': 'probe-1', 'parts': [{'kind': 'text', 'text': '라면 있어요?'}]}}}


def candidates(base, card_urls):
    base = str(base or '').rstrip('/')
    out = []
    for u in list(card_urls) + [base, base + '/', base + '/a2a', base + '/rpc', base + '/api/a2a']:
        if u and u not in out:
            out.append(u)
    return out


def card_urls(card):
    found = []
    if not isinstance(card, dict):
        return found
    for k in ('url', 'endpoint', 'a2a_url', 'rpc_url'):
        v = card.get(k)
        if isinstance(v, str) and v.startswith('http'):
            found.append(v)
    for k in ('additionalInterfaces', 'interfaces'):
        v = card.get(k)
        if isinstance(v, list):
            for e in v:
                if isinstance(e, dict) and isinstance(e.get('url'), str) and e['url'].startswith('http'):
                    found.append(e['url'])
    return found


def run(args, kit):
    base = str(getattr(kit, 'shop_url', '') or '').rstrip('/')
    if not base:
        return {'ok': False, 'error': 'kit.shop_url empty', 'results': []}
    card_info = {'status': None, 'url_fields': [], 'error': None}
    urls = []
    try:
        r = httpx.get(base + '/.well-known/agent-card.json', timeout=10)
        card_info['status'] = r.status_code
        if r.status_code == 200:
            try:
                urls = card_urls(r.json())
            except Exception:
                card_info['error'] = 'card not json'
        card_info['url_fields'] = urls
    except Exception as ex:
        card_info['error'] = str(ex)[:200]
    results = []
    any_ok = False
    for u in candidates(base, urls):
        e = {'url': u, 'status': None, 'reply_snippet': '', 'error': None}
        try:
            p = httpx.post(u, json=MSG, headers={'content-type': 'application/json'}, timeout=10)
            e['status'] = p.status_code
            e['reply_snippet'] = (p.text or '')[:200]
            if p.status_code == 200:
                try:
                    b = p.json()
                    if isinstance(b, dict) and 'result' in b:
                        any_ok = True
                except Exception:
                    pass
        except Exception as ex:
            e['error'] = str(ex)[:200]
        results.append(e)
    return {'ok': any_ok, 'card': card_info, 'results': results}
