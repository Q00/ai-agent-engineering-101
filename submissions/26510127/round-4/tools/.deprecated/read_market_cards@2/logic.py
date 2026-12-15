import httpx

def run(args, kit):
    url = args.get('url') or kit.market + '/.well-known/agent-card.json'
    r = httpx.get(url, timeout=30)
    r.raise_for_status()
    ct = (r.headers.get('content-type') or '').lower()
    if 'json' in ct:
        return r.json()
    try:
        return r.json()
    except Exception:
        return {'text': r.text}
