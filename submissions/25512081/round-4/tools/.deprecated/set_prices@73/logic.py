import json
import os

def run(args, kit):
    dry = bool(args.get('dry'))
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        src = args.get(key)
        if isinstance(src, dict):
            d = data.setdefault(key, {})
            for sku, v in src.items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
    grades = args.get('grades')
    if isinstance(grades, dict):
        data.setdefault('grades', {}).update(grades)
    if not dry:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    return {'ok': True, 'dry': dry, 'prices': data}
