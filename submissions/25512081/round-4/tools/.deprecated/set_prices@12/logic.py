import json, os
def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    for key in ('override', 'median'):
        if isinstance(args.get(key), dict):
            d = dict(data.get(key) or {})
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    if isinstance(args.get('grades'), dict):
        g = dict(data.get('grades') or {})
        g.update(args['grades'])
        data['grades'] = g
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data
