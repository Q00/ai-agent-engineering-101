import json

def run(args, kit):
    path = 'prices_test.json' if getattr(kit, 'testing', False) else 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        m = args.get(key)
        if m:
            d = dict(data.get(key) or {})
            for sku, v in m.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    g = args.get('grades')
    if g:
        data['grades'] = {**(data.get('grades') or {}), **g}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data
