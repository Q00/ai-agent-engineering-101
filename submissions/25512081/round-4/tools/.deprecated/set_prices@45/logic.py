import json
def run(args, kit):
    try:
        with open('prices.json', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    for key in ('override', 'median'):
        ch = args.get(key) or {}
        cur = dict(data.get(key) or {})
        for sku, v in ch.items():
            if v is None:
                cur.pop(sku, None)
            else:
                cur[sku] = int(v)
        data[key] = cur
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    if not args.get('dry'):
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': bool(args.get('dry')), 'prices': data}
