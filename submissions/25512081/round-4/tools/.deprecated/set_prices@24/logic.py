import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    for key in ('override', 'median'):
        if key in args and isinstance(args[key], dict):
            d = cur.get(key) or {}
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            cur[key] = d
    if 'grades' in args and isinstance(args['grades'], dict):
        cur['grades'] = args['grades']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': cur}
