import json, os

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def _merge(base, add):
    out = dict(base or {})
    for k, v in (add or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = int(v)
    return out

def run(args, kit):
    p = _load()
    p['override'] = _merge(p.get('override'), args.get('override'))
    p['median'] = _merge(p.get('median'), args.get('median'))
    if args.get('grades'):
        p['grades'] = args['grades']
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False, indent=1)
        os.replace('prices.json.tmp', 'prices.json')
    return {'ok': True, 'dry': dry, 'prices': p}
