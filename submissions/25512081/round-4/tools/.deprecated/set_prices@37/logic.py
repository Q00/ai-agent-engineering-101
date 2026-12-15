import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    dry = bool(args.get('dry', False))
    for key in ('override', 'median'):
        if isinstance(args.get(key), dict):
            cur = data.get(key) or {}
            for sku, val in args[key].items():
                if val is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(val)
            data[key] = cur
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
    return {'ok': True, 'prices': data, 'dry': dry}
