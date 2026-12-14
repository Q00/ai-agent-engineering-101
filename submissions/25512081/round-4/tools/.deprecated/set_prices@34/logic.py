import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    for key in ('override', 'median'):
        if args.get(key):
            cur = dict(data.get(key) or {})
            for sku, v in args[key].items():
                if v is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(v)
            data[key] = cur
    if args.get('grades'):
        data['grades'] = args['grades']
    if not args.get('dry'):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
