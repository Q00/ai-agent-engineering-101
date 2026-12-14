import json
def run(args, kit):
    dry = bool(args.get('dry', False))
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            prices = json.load(f)
    except FileNotFoundError:
        prices = {}
    for key in ('override', 'median'):
        changes = args.get(key) or {}
        if not isinstance(changes, dict):
            return {'ok': False, 'error': key + ' must be an object'}
        table = dict(prices.get(key) or {})
        for sku, val in changes.items():
            if val is None:
                table.pop(sku, None)
            else:
                table[sku] = int(val)
        if table or key in prices:
            prices[key] = table
    grades = args.get('grades')
    if grades is not None:
        if not isinstance(grades, dict):
            return {'ok': False, 'error': 'grades must be an object'}
        prices['grades'] = {k: float(v) for k, v in grades.items() if k in ('A', 'B', 'C')}
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(prices, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': prices}
