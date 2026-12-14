import json
from pathlib import Path

def run(args, kit):
    result = {}
    for name in ('directives.json', 'market_apis.json'):
        path = Path('app-data') / name
        try:
            result[name] = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            result[name] = {'error': 'not found'}
        except Exception as exc:
            result[name] = {'error': str(exc)}
    return result
