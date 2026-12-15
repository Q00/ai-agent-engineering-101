import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        bucket = dict(data.get(key) or {})
        for sku, val in (args.get(key) or {}).items():
            if val is None:
                bucket.pop(sku, None)
            else:
                bucket[sku] = int(val)
        data[key] = bucket
    if args.get('grades'):
        data['grades'] = args['grades']
    dry = bool(args.get('dry'))
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
    return {'ok': True, 'prices': data, 'dry': dry}
