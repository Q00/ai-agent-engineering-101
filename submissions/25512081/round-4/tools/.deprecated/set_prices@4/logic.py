import json
def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        data.setdefault(key, {})
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                data[key].pop(sku, None)
            else:
                data[key][sku] = int(v)
    if isinstance(args.get('grades'), dict):
        data.setdefault('grades', {}).update(args['grades'])
    if not kit.testing:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return data
