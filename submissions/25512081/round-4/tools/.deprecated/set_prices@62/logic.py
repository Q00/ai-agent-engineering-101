import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        bucket = data.setdefault(key, {})
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                bucket.pop(sku, None)
            else:
                bucket[sku] = int(v)
    if args.get('grades'):
        data['grades'] = args['grades']
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': data}
