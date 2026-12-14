import json

def run(args, kit):
    path = 'prices.json'
    dry = bool(args.get('dry'))
    try:
        with open(path, encoding='utf-8') as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    if not isinstance(cur, dict):
        cur = {}
    for key in ('override', 'median'):
        d = cur.get(key) or {}
        for sku, v in (args.get(key) or {}).items():
            if v is None:
                d.pop(sku, None)
            else:
                d[sku] = int(v)
        cur[key] = d
    grades = args.get('grades')
    if grades:
        cur['grades'] = grades
    if not dry:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': cur}
