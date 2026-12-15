import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    for key in ('override', 'median'):
        cur.setdefault(key, {})
        for sku, val in (args.get(key) or {}).items():
            if val is None:
                cur[key].pop(sku, None)
            else:
                cur[key][sku] = int(val)
    if args.get('grades'):
        cur['grades'] = args['grades']
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cur, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return {'ok': True, 'prices': cur}
