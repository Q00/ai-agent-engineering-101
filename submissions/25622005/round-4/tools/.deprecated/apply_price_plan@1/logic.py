import json
from pathlib import Path

def run(args, kit):
    plan = json.loads(Path('app-data/price_plan.json').read_text(encoding='utf-8'))
    path = Path('prices.json')
    current = json.loads(path.read_text(encoding='utf-8'))
    rows = plan.get('prices', [])
    values = current.get('prices', current) if isinstance(current, dict) else current
    by_unit = {r.get('unit'): r for r in rows if r.get('unit') and r.get('등급') == 'C'}
    changed = 0
    iterable = values.values() if isinstance(values, dict) else values
    for entry in iterable:
        if not isinstance(entry, dict):
            continue
        row = by_unit.get(entry.get('unit'))
        if row:
            entry['price'] = row['가격']
            changed += 1
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'changed': changed, 'planned_c': len(by_unit)}
