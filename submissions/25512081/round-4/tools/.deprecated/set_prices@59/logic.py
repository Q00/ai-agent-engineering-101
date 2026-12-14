import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        changes = args.get(key) or {}
        if changes:
            cur = data.get(key) or {}
            for sku, val in changes.items():
                if val is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(val)
            data[key] = cur
    if args.get('grades'):
        data['grades'] = args['grades']
    dry = bool(args.get('dry'))
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': data}
