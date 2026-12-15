import json, os

def _load(path):
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
            if isinstance(d, dict):
                return d
    return {}

def _merge(base, changes):
    out = dict(base) if isinstance(base, dict) else {}
    for k, v in (changes or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[str(k)] = int(v)
    return out

def run(args, kit):
    args = args or {}
    path = 'prices.json'
    data = _load(path)
    data['override'] = _merge(data.get('override', {}), args.get('override'))
    data['median'] = _merge(data.get('median', {}), args.get('median'))
    if isinstance(args.get('grades'), dict):
        g = dict(data.get('grades', {}))
        g.update(args['grades'])
        data['grades'] = g
    dry = bool(args.get('dry'))
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return {'ok': True, 'dry': dry, 'prices': data}
