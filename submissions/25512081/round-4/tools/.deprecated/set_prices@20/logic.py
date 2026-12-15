import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        src = args.get(key)
        if isinstance(src, dict):
            d = data.get(key) or {}
            for sku, v in src.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'prices': data}
