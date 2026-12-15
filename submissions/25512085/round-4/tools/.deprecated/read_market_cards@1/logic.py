import httpx

def run(args, kit):
    urls = [kit.market.rstrip('/') + '/.well-known/agent-card.json']
    try:
        r = httpx.get(urls[0], timeout=15)
        r.raise_for_status()
        directory = r.json()
        out = {'directory': directory}
        entities = directory.get('entities', [])
        out['cards'] = {}
        for entity in entities:
            url = entity.get('card')
            if not url:
                continue
            try:
                response = httpx.get(url, timeout=15)
                response.raise_for_status()
                out['cards'][entity.get('id', url)] = response.json()
            except Exception as exc:
                out['cards'][entity.get('id', url)] = {'error': str(exc)}
        return out
    except Exception as exc:
        return {'error': str(exc)}
