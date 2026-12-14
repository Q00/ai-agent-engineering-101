import json

def run(args, kit):
    dry = bool(args.get('dry'))
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        data.setdefault(key, {})
        if not isinstance(data[key], dict):
            data[key] = {}
        m = args.get(key) or {}
        for sku, v in m.items():
            if v is None:
                data[key].pop(sku, None)
            else:
                data[key][sku] = int(v)
    if args.get('grades'):
        data['grades'] = args['grades']
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': data}
