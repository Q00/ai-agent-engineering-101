import json, os

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}

def run(args, kit):
    args = args or {}
    p = _load()
    for key in ('override', 'median'):
        ch = args.get(key) or {}
        if not ch:
            continue
        sub = p.get(key) if isinstance(p.get(key), dict) else {}
        for sku, v in ch.items():
            if v is None:
                sub.pop(sku, None)
            else:
                sub[sku] = int(v)
        p[key] = sub
    g = args.get('grades')
    if isinstance(g, dict) and g:
        p['grades'] = {k: float(v) for k, v in g.items()}
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace('prices.json.tmp', 'prices.json')
    return {'ok': True, 'prices': p, 'dry': dry}
