import json

def run(args, kit):
    try:
        data = json.load(open('prices.json', encoding='utf-8'))
    except Exception:
        data = {}
    for key in ('override', 'median'):
        for sku, val in (args.get(key) or {}).items():
            bucket = data.setdefault(key, {})
            if val is None:
                bucket.pop(sku, None)
            else:
                bucket[sku] = int(val)
    if args.get('grades'):
        data['grades'] = args['grades']
    if not args.get('dry'):
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': bool(args.get('dry')), 'prices': data}
