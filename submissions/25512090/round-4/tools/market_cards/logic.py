import json

BASE = 'https://market.ourolabs.ai'

def _get(client, url):
    r = client.get(url, timeout=20)
    r.raise_for_status()
    return r.json()

def run(args, kit):
    import httpx
    try:
        with httpx.Client() as client:
            directory = _get(client, BASE + '/.well-known/agent-card.json')
            wholesale = _get(client, BASE + '/entities/wholesale/.well-known/agent-card.json')
        return {'directory': directory, 'wholesale': wholesale}
    except Exception as e:
        return {'error': str(e)}
