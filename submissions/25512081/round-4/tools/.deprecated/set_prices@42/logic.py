import json, os

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def run(args, kit):
    d = _load()
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        m = args.get(key) or {}
        cur = dict(d.get(key) or {})
        for sku, v in m.items():
            if v is None:
                cur.pop(sku, None)
            else:
                cur[sku] = int(v)
        d[key] = cur
    if args.get('grades'):
        d['grades'] = {k: float(v) for k, v in args['grades'].items()}
    if not dry:
        tmp = 'prices.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, 'prices.json')
    return {'ok': True, 'prices': d, 'dry': dry}
