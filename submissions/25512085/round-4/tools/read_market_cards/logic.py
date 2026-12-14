import httpx

def run(args, kit):
    entity = args.get('entity', 'forum')
    base = kit.market.rstrip('/')
    try:
        directory = httpx.get(base + '/.well-known/agent-card.json', timeout=15).json()
        ent = next((x for x in directory.get('entities', []) if x.get('id') == entity), None)
        if not ent:
            return {'error': 'unknown entity'}
        card = httpx.get(ent['card'], timeout=15).json()
        return {'id': entity, 'name': card.get('name'), 'skills': card.get('skills', [])}
    except Exception as exc:
        return {'error': str(exc)}
