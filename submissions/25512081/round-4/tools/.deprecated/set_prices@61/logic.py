import json, os

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    override = dict(data.get('override', {}))
    median = dict(data.get('median', {}))
    grades = data.get('grades', {})
    for key, target in (('override', override), ('median', median)):
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                target.pop(sku, None)
            else:
                target[sku] = int(v)
    if isinstance(args.get('grades'), dict):
        grades = args['grades']
    out = dict(data)
    out['override'] = override
    out['median'] = median
    out['grades'] = grades
    if not args.get('dry'):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=1, sort_keys=True)
    return {'ok': True, 'dry': bool(args.get('dry')), 'prices': out}
