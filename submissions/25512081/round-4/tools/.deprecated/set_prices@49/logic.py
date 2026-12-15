import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    def merge(key):
        d = data.get(key)
        if not isinstance(d, dict):
            d = {}
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                d.pop(sku, None)
            else:
                d[sku] = int(v)
        return d
    data['override'] = merge('override')
    data['median'] = merge('median')
    if isinstance(args.get('grades'), dict):
        data['grades'] = {k: float(v) for k, v in args['grades'].items()}
    dry = bool(args.get('dry'))
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data, 'dry': dry}
