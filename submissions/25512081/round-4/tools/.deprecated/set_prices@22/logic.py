import json

def run(args, kit):
    try:
        cur = json.load(open('prices.json', encoding='utf-8'))
    except Exception:
        cur = {}
    for key in ('override', 'median'):
        if isinstance(args.get(key), dict):
            d = cur.get(key) or {}
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            cur[key] = d
    if isinstance(args.get('grades'), dict):
        cur['grades'] = args['grades']
    with open('prices.json', 'w', encoding='utf-8') as f:
        json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': cur}
