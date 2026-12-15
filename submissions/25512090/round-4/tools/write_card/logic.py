import json

def run(args, kit):
    name = str(args.get('name') or kit.name)
    desc = str(args.get('description_ko') or '').strip()
    if not desc:
        return {'ok': False, 'error': 'description_ko is required'}
    skills = [str(s) for s in (args.get('skills') or [])][:12]
    card = {
        'name': name,
        'description': desc,
        'skills': skills,
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'path': 'card.json', 'name': name}
