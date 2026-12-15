import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            prices = json.load(f)
    except Exception:
        prices = {}
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        m = args.get(key)
        if isinstance(m, dict):
            cur = prices.get(key) or {}
            for sku, v in m.items():
                if v is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(v)
            prices[key] = cur
    g = args.get('grades')
    if isinstance(g, dict):
        prices['grades'] = g
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(prices, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': prices}
