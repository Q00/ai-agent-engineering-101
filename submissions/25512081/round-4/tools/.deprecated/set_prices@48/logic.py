import json, os

def _load(p):
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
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
    args = args or {}
    dry = bool(args.get('dry'))
    data = _load('prices.json')
    data['override'] = _merge(data.get('override'), args.get('override'))
    data['median'] = _merge(data.get('median'), args.get('median'))
    if isinstance(args.get('grades'), dict):
        data['grades'] = args['grades']
    if not dry:
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
        os.replace('prices.json.tmp', 'prices.json')
    return {'ok': True, 'prices': data, 'dry': dry}
