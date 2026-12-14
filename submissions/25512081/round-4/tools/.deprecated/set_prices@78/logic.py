import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        if isinstance(args.get(key), dict):
            d = data.get(key) or {}
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    dry = bool(args.get('dry'))
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'dry': dry, 'prices': data}
