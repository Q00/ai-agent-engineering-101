import json, os

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    for key in ('override', 'median'):
        src = args.get(key) or {}
        dst = data.setdefault(key, {})
        for sku, val in src.items():
            if val is None:
                dst.pop(sku, None)
            else:
                dst[sku] = int(val)
    if isinstance(args.get('grades'), dict):
        data.setdefault('grades', {}).update(args['grades'])
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
