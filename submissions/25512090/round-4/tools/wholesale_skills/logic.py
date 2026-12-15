URL = 'https://market.ourolabs.ai/entities/wholesale/.well-known/agent-card.json'

def run(args, kit):
    import httpx
    try:
        with httpx.Client() as client:
            r = client.get(URL, timeout=20)
            r.raise_for_status()
            card = r.json()
        skills = []
        for s in card.get('skills', []) or []:
            skills.append({
                'id': s.get('id'),
                'name': s.get('name'),
                'description': s.get('description'),
                'http': s.get('http'),
            })
        return {'skills': skills}
    except Exception as e:
        return {'error': str(e)}
