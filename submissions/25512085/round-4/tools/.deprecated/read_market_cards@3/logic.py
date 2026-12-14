import httpx

def run(args, kit):
    base = kit.market.rstrip('/')
    try:
        directory = httpx.get(base + '/.well-known/agent-card.json', timeout=15).json()
        result = {}
        for ent in directory.get('entities', []):
            try:
                card = httpx.get(ent['card'], timeout=15).json()
                skills = []
                for skill in card.get('skills', []):
                    skills.append({k: skill.get(k) for k in ('id', 'name', 'description', 'http', 'examples') if k in skill})
                result[ent.get('id', ent['card'])] = {'name': card.get('name'), 'skills': skills}
            except Exception as exc:
                result[ent.get('id', ent.get('card', 'unknown'))] = {'error': str(exc)}
        return {'cards': result}
    except Exception as exc:
        return {'error': str(exc)}
