import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        cur = data.get(key) or {}
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                cur.pop(sku, None)
            else:
                cur[sku] = int(v)
        data[key] = cur
    if args.get('grades'):
        g = data.get('grades') or {}
        for k, v in args['grades'].items():
            g[k] = float(v)
        data['grades'] = g
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
