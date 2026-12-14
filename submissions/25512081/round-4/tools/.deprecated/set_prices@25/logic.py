import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            p = json.load(f)
    except Exception:
        p = {}
    for key in ('override', 'median'):
        upd = args.get(key) or {}
        d = p.get(key) or {}
        for k, v in upd.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = int(v)
        p[key] = d
    if args.get('grades'):
        p['grades'] = args['grades']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(p, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': p}
