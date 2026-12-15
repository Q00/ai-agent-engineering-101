import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    for key in ('override', 'median'):
        changes = args.get(key) or {}
        if not isinstance(changes, dict):
            continue
        bucket = data.get(key)
        if not isinstance(bucket, dict):
            bucket = {}
        for sku, val in changes.items():
            if val is None:
                bucket.pop(sku, None)
            else:
                bucket[sku] = int(val)
        data[key] = bucket
    grades = args.get('grades')
    if isinstance(grades, dict):
        data['grades'] = {k: float(v) for k, v in grades.items()}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return {'ok': True, 'prices': data}
