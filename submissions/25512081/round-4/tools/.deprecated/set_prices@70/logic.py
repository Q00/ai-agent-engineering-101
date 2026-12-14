import json

def _load():
    try:
        with open('prices.json') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def _merge(base, delta):
    out = dict(base or {})
    for k, v in (delta or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = int(v)
    return out

def run(args, kit):
    data = _load()
    new = dict(data)
    new['override'] = _merge(data.get('override'), args.get('override'))
    new['median'] = _merge(data.get('median'), args.get('median'))
    if args.get('grades') is not None:
        new['grades'] = args['grades']
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json', 'w') as f:
            json.dump(new, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'dry': dry, 'prices': new}
