import json
def run(args, kit):
    try:
        with open('prices.json', encoding='utf-8') as f:
            p = json.load(f)
    except Exception:
        p = {}
    if not isinstance(p, dict):
        p = {}
    for key in ('override', 'median'):
        p.setdefault(key, {})
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                p[key].pop(sku, None)
            else:
                p[key][sku] = int(v)
    if isinstance(args.get('grades'), dict):
        p['grades'] = {k: float(v) for k, v in args['grades'].items()}
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': p, 'dry': dry}
