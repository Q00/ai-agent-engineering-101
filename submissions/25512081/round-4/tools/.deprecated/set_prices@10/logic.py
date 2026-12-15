import json

def run(args, kit):
    p = 'prices.json'
    try:
        with open(p, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    for key in ('override', 'median'):
        src = args.get(key)
        if isinstance(src, dict):
            dst = data.setdefault(key, {})
            for sku, v in src.items():
                if v is None:
                    dst.pop(sku, None)
                else:
                    dst[sku] = int(v)
    grades = args.get('grades')
    if isinstance(grades, dict):
        merged = dict(data.get('grades', {}))
        merged.update(grades)
        data['grades'] = merged
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
