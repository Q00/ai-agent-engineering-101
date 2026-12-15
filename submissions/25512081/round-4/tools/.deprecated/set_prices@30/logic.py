import json, os

def _merge(data, args):
    data = dict(data)
    for key in ('override', 'median'):
        if key in args and isinstance(args[key], dict):
            cur = dict(data.get(key) or {})
            for sku, v in args[key].items():
                if v is None:
                    cur.pop(sku, None)
                else:
                    cur[sku] = int(v)
            data[key] = cur
    if 'grades' in args and isinstance(args['grades'], dict):
        data['grades'] = args['grades']
    return data

def run(args, kit):
    path = 'prices.json'
    data = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    data = _merge(data, args)
    if args.get('dry'):
        return {'ok': True, 'dry': True, 'prices': data}
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return {'ok': True, 'prices': data}
