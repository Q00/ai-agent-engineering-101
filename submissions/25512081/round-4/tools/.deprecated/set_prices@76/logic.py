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
    try:
        for key in ('override', 'median'):
            src = args.get(key) or {}
            if not isinstance(src, dict):
                return {'ok': False, 'error': key + ' must be an object'}
            bucket = data.get(key) or {}
            for sku, v in src.items():
                if v is None:
                    bucket.pop(sku, None)
                else:
                    bucket[sku] = int(v)
            data[key] = bucket
        grades = args.get('grades')
        if isinstance(grades, dict):
            g = data.get('grades') or {}
            g.update(grades)
            data['grades'] = g
    except (TypeError, ValueError) as e:
        return {'ok': False, 'error': str(e)}
    dry = bool(args.get('dry'))
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
    return {'ok': True, 'dry': dry, 'prices': data}
