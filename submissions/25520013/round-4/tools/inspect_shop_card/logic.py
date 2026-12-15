import json
from pathlib import Path


def run(args, kit):
    if kit.testing:
        return {'card': {'products': []}}
    path = Path('card.json')
    if not path.is_file():
        return {'error': 'card.json 없음'}
    return {'card': json.loads(path.read_text(encoding='utf-8'))}
