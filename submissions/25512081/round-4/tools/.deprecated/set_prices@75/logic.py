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
        patch = args.get(key)
        if isinstance(patch, dict):
            d = cur.get(key) or {}
            for sku, v in patch.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            cur[key] = d
    if isinstance(args.get('grades'), dict):
        cur['grades'] = args['grades']
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': cur}
