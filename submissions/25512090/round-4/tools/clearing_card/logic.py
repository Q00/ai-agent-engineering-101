import json
import httpx

def run(args, kit):
    url = kit.market.rstrip('/') + '/entities/clearing/.well-known/agent-card.json'
    try:
        r = httpx.get(url, timeout=20)
        r.raise_for_status()
        return {'card': r.json()}
    except Exception as e:
        return {'error': str(e)}
