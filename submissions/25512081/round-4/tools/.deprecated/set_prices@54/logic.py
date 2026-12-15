import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        cur.setdefault(key, {})
        for sku, val in (args.get(key) or {}).items():
            if val is None:
                cur[key].pop(sku, None)
            else:
                cur[key][sku] = int(val)
    if args.get('grades'):
        cur['grades'] = args['grades']
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': cur}
