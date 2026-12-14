import json

def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _merge(base, changes):
    out = dict(base or {})
    for k, v in (changes or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = int(v)
    return out

def run(args, kit):
    path = 'prices.json'
    data = _load(path)
    dry = bool(args.get('dry'))
    data['override'] = _merge(data.get('override'), args.get('override'))
    data['median'] = _merge(data.get('median'), args.get('median'))
    if args.get('grades'):
        data['grades'] = args['grades']
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'prices': data, 'dry': dry}
