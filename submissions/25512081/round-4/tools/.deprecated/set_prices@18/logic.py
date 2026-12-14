import json, os

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    for key in ('override', 'median'):
        src = args.get(key)
        if not src:
            continue
        d = data.setdefault(key, {})
        for sku, v in src.items():
            if v is None:
                d.pop(sku, None)
            else:
                d[sku] = int(v)
    if args.get('grades'):
        data['grades'] = args['grades']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
