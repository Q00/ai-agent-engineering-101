import json, os

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    for key in ('override', 'median'):
        if isinstance(args.get(key), dict):
            cur = dict(data.get(key) or {})
            for sku, v in args[key].items():
                if v is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(v)
            data[key] = cur
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    if not kit.testing:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return data
