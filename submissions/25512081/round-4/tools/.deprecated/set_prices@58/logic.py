import json

def run(args, kit):
    try:
        with open('prices.json', encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        cur = data.get(key) if isinstance(data.get(key), dict) else {}
        for sku, val in (args.get(key) or {}).items():
            if val is None:
                cur.pop(sku, None)
            else:
                cur[sku] = int(val)
        data[key] = cur
    if args.get('grades'):
        data['grades'] = args['grades']
    if not args.get('dry'):
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': bool(args.get('dry')), 'prices': data}
