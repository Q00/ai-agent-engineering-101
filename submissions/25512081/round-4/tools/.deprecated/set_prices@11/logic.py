import json

def run(args, kit):
    path = 'prices_test.json' if getattr(kit, 'testing', False) else 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        src = args.get(key)
        if isinstance(src, dict):
            d = data.setdefault(key, {})
            for sku, v in src.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
    g = args.get('grades')
    if isinstance(g, dict):
        gd = data.setdefault('grades', {})
        for k, v in g.items():
            gd[k] = float(v)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data
