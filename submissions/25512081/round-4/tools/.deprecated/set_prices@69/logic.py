import json, os

def run(args, kit):
    dry = bool(args.get('dry', False))
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            prices = json.load(f)
    except FileNotFoundError:
        prices = {}
    if not isinstance(prices, dict):
        prices = {}
    for key in ('override', 'median'):
        patch = args.get(key)
        if isinstance(patch, dict):
            cur = prices.get(key)
            if not isinstance(cur, dict):
                cur = {}
            for sku, val in patch.items():
                if val is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(val)
            prices[key] = cur
    grades = args.get('grades')
    if isinstance(grades, dict):
        prices['grades'] = grades
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(prices, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return {'ok': True, 'dry': dry, 'prices': prices}
