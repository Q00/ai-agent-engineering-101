import httpx

def run(args, kit):
    url = args.get('url') or kit.market + '/.well-known/agent-card.json'
    r = httpx.get(url, timeout=30)
    r.raise_for_status()
    return r.json()