import json, os

def _load():
    if os.path.exists('prices.json'):
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    return {}

def run(args, kit):
    args = args or {}
    prices = _load()
    for key in ('override', 'median'):
        changes = args.get(key) or {}
        if not changes:
            continue
        table = dict(prices.get(key) or {})
        for sku, val in changes.items():
            if val is None:
                table.pop(sku, None)
            else:
                table[sku] = int(val)
        prices[key] = table
    grades = args.get('grades')
    if grades:
        prices['grades'] = {k: float(v) for k, v in grades.items()}
    if not args.get('dry'):
        tmp = 'prices.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(prices, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, 'prices.json')
    return {'ok': True, 'prices': prices, 'dry': bool(args.get('dry'))}
