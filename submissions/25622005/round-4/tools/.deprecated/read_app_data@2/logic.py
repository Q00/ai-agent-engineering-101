import json
from pathlib import Path

ALLOWED = {'directives.json', 'market_apis.json', 'demand_forecast.json', 'price_plan.json', 'promo_plan.json', 'customer_memory.json'}

def run(args, kit):
    names = args.get('file', ['directives.json', 'market_apis.json'])
    if isinstance(names, str):
        names = [names]
    result = {}
    for name in names:
        if name not in ALLOWED:
            result[name] = {'error': 'file not allowed'}
            continue
        try:
            result[name] = json.loads((Path('app-data') / name).read_text(encoding='utf-8'))
        except FileNotFoundError:
            result[name] = {'error': 'not found'}
        except Exception as exc:
            result[name] = {'error': str(exc)}
    return result
