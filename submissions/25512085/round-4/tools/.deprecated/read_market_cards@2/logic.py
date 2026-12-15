import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    urls = [base + '/.well-known/agent-card.json']
    try:
        directory = httpx.get(urls[0], timeout=15).json()
        entities = {}
        for ent in directory.get('entities', []):
            try:
                card = httpx.get(ent['card'], timeout=15).json()
                entities[ent.get('id', ent['card'])] = {
                    'name': card.get('name'),
                    'description': card.get('description'),
                    'skills': card.get('skills', [])
                }
            except Exception as exc:
                entities[ent.get('id', ent.get('card', 'unknown'))] = {'error': str(exc)}
        return {'directory': {'name': directory.get('name'), 'version': directory.get('version'), 'entities': directory.get('entities'), 'conventions': directory.get('conventions')}, 'cards': entities}
    except Exception as exc:
        return {'error': str(exc)}
