import json
from pathlib import Path

def run(args, kit):
    p = Path('card.json')
    c = json.loads(p.read_text())
    old = '한계란 20구 C 4,050(12/1 15:47); '
    if isinstance(c.get('description'), str):
        c['description'] = c['description'].replace(old, '')
    skills = c.get('skills', [])
    if isinstance(skills, list):
        for i, s in enumerate(skills):
            if isinstance(s, dict) and s.get('id') == 'fresh_food':
                s['description'] = s.get('description', '').replace('취나물, 20구 계란, 40구 계란, 총각김치', '취나물, 40구 계란, 총각김치')
                if isinstance(s.get('tags'), list):
                    s['tags'] = [x for x in s['tags'] if x != '20구']
            elif isinstance(s, str):
                skills[i] = s.replace('취나물, 20구 계란, 40구 계란, 총각김치', '취나물, 40구 계란, 총각김치').replace('20구 계란', '')
    p.write_text(json.dumps(c, ensure_ascii=False, indent=2))
    return {'ok': True, 'description': c.get('description', '')}
