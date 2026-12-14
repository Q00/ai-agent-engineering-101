import json

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def run(args, kit):
    dry = bool(args.get('dry'))
    p = _load()
    for key in ('override', 'median'):
        d = dict(p.get(key) or {})
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                d.pop(sku, None)
            else:
                d[sku] = int(v)
        p[key] = d
    if args.get('grades') is not None:
        p['grades'] = args['grades']
    if not dry:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': p}
