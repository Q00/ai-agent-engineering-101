import json

PATH = 'prices.json'

def _load():
    try:
        with open(PATH, encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    return data

def _merge(d, changes):
    d = dict(d or {})
    for sku, val in (changes or {}).items():
        if val is None:
            d.pop(sku, None)
        else:
            d[str(sku)] = int(val)
    return d

def run(args, kit):
    args = args or {}
    data = _load()
    data['override'] = _merge(data.get('override'), args.get('override'))
    data['median'] = _merge(data.get('median'), args.get('median'))
    if isinstance(args.get('grades'), dict):
        g = dict(data.get('grades') or {})
        for k, v in args['grades'].items():
            g[k] = float(v)
        data['grades'] = g
    dry = bool(args.get('dry'))
    if not dry:
        with open(PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return json.dumps({'ok': True, 'prices': data, 'dry': dry}, ensure_ascii=False)
