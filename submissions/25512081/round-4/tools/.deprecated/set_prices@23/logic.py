import json, os

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    for key in ('override', 'median'):
        sec = dict(data.get(key) or {})
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                sec.pop(sku, None)
            else:
                sec[sku] = int(v)
        data[key] = sec
    if args.get('grades'):
        data['grades'] = {k: float(v) for k, v in args['grades'].items()}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
