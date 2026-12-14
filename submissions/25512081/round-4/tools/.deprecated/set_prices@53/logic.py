import json

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}

def _merge(base, delta):
    out = dict(base or {})
    for k, v in (delta or {}).items():
        if v is None:
            out.pop(str(k), None)
        else:
            out[str(k)] = int(v)
    return out

def run(args, kit):
    data = _load()
    data['override'] = _merge(data.get('override'), args.get('override'))
    data['median'] = _merge(data.get('median'), args.get('median'))
    if args.get('grades'):
        data['grades'] = {k: float(v) for k, v in args['grades'].items()}
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': data}
