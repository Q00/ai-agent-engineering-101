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
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        m = args.get(key)
        if isinstance(m, dict):
            d = data.setdefault(key, {})
            for sku, v in m.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
    g = args.get('grades')
    if isinstance(g, dict):
        data['grades'] = g
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': data}
