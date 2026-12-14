import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        if key in args and isinstance(args[key], dict):
            d = data.get(key) or {}
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    if 'grades' in args and isinstance(args['grades'], dict):
        data['grades'] = args['grades']
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return {'ok': True, 'dry': dry, 'prices': data}
