import json, os

def _load(path):
    if not os.path.exists(path):
        return {}
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def run(args, kit):
    path = 'prices.json'
    data = _load(path)
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        m = args.get(key)
        if isinstance(m, dict):
            d = data.get(key)
            if not isinstance(d, dict):
                d = {}
            for sku, v in m.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            data[key] = d
    grades = args.get('grades')
    if isinstance(grades, dict):
        data['grades'] = grades
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, path)
    return {'ok': True, 'prices': data, 'dry': dry}
