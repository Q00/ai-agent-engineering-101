import json

def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}

def _merge(base, patch):
    out = dict(base or {})
    for k, v in (patch or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = int(v)
    return out

def run(args, kit):
    args = args or {}
    cur = _load('prices.json')
    new = dict(cur)
    new['override'] = _merge(cur.get('override', {}), args.get('override'))
    new['median'] = _merge(cur.get('median', {}), args.get('median'))
    if isinstance(args.get('grades'), dict):
        g = dict(cur.get('grades', {}))
        g.update(args['grades'])
        new['grades'] = g
    if not args.get('dry'):
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(new, f, ensure_ascii=False, indent=1, sort_keys=True)
    return {'ok': True, 'prices': new, 'dry': bool(args.get('dry'))}
