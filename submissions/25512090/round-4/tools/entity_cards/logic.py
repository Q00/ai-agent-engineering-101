BASE = 'https://market.ourolabs.ai'

def _get(client, url):
    r = client.get(url, timeout=20)
    r.raise_for_status()
    return r.json()

def run(args, kit):
    import httpx
    try:
        with httpx.Client() as client:
            return {
                'orders': _get(client, BASE + '/entities/orders/.well-known/agent-card.json'),
                'wholesale': _get(client, BASE + '/entities/wholesale/.well-known/agent-card.json'),
                'board': _get(client, BASE + '/entities/board/.well-known/agent-card.json'),
            }
    except Exception as e:
        return {'error': str(e)}
