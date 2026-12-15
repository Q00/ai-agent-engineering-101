import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            prices = json.load(f)
    except FileNotFoundError:
        prices = {}
    dry = bool(args.get('dry', False))
    for key in ('override', 'median'):
        changes = args.get(key)
        if not changes:
            continue
        bucket = prices.setdefault(key, {})
        for sku, val in changes.items():
            if val is None:
                bucket.pop(sku, None)
            else:
                bucket[sku] = int(val)
    if args.get('grades'):
        prices['grades'] = args['grades']
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(prices, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, path)
    return {'ok': True, 'prices': prices, 'dry': dry}
