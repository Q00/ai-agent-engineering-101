import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            prices = json.load(f)
    except FileNotFoundError:
        prices = {}
    for key in ('override', 'median'):
        src = args.get(key) or {}
        dst = prices.setdefault(key, {})
        for sku, val in src.items():
            if val is None:
                dst.pop(sku, None)
            else:
                dst[sku] = int(val)
    if args.get('grades'):
        prices['grades'] = args['grades']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(prices, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': prices}
