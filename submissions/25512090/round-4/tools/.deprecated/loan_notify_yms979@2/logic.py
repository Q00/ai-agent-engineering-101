import httpx, uuid

BASES = ['https://aye-matches-london-adaptor.trycloudflare.com', 'https://blink-portions-mold-certificate.trycloudflare.com', 'https://liberal-special-destinations-else.trycloudflare.com', 'https://lines-firmware-regression-tape.trycloudflare.com', 'https://reflects-pairs-adaptation-rico.trycloudflare.com', 'https://specs-presently-moreover-appropriations.trycloudflare.com', 'https://syndrome-contribute-produce-males.trycloudflare.com']

def run(args, kit):
    text = args['text']
    for base in BASES:
        try:
            c = httpx.get(base + '/.well-known/agent-card.json', timeout=20).json()
        except Exception:
            continue
        if 'yms979' not in str(c.get('name', '')):
            continue
        ep = c.get('url') or base
        body = {'jsonrpc': '2.0', 'id': str(uuid.uuid4()), 'method': 'message/send', 'params': {'message': {'kind': 'message', 'messageId': str(uuid.uuid4()), 'role': 'user', 'parts': [{'kind': 'text', 'text': text}]}}}
        r = httpx.post(ep, json=body, timeout=60)
        return {'endpoint': ep, 'status': r.status_code, 'reply': r.text[:2000]}
    return {'error': 'no yms979 card among verified urls'}
