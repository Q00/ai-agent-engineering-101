import json, os

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}

def _merge(d, key, changes):
    m = dict(d.get(key) or {})
    for k, v in (changes or {}).items():
        if v is None:
            m.pop(k, None)
        else:
            m[k] = int(v)
    return m

def run(args, kit):
    args = args or {}
    d = _load()
    for key in ('override', 'median'):
        if args.get(key) is not None:
            d[key] = _merge(d, key, args.get(key))
    if isinstance(args.get('grades'), dict):
        g = dict(d.get('grades') or {})
        for k, v in args['grades'].items():
            g[k] = v
        d['grades'] = g
    dry = bool(args.get('dry'))
    if not dry:
        tmp = 'prices.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, 'prices.json')
    return {'ok': True, 'dry': dry, 'prices': d}
