import json
from pathlib import Path

def apply_rows(current, planned):
    by_unit = {str(r['unit']): r['가격'] for r in planned if r.get('unit') and r.get('등급') in ('A', 'B', 'C')}
    rows = current if isinstance(current, list) else current.get('prices', [])
    changed = 0
    for row in rows:
        unit = str(row.get('unit', ''))
        if unit in by_unit:
            row['가격'] = by_unit[unit]
            changed += 1
    return current, changed, len(by_unit)

def run(args, kit):
    plan = json.loads(Path('app-data/price_plan.json').read_text(encoding='utf-8'))
    path = Path('prices.json')
    current = json.loads(path.read_text(encoding='utf-8'))
    updated, changed, planned = apply_rows(current, plan.get('prices', []))
    path.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'changed': changed, 'planned': planned}
