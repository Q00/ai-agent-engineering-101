import json, os

def run(args, kit):
    path = 'prices.json'
    cur = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            cur = json.load(f)
    for key in ('override', 'median'):
        if key in args and isinstance(args[key], dict):
            d = dict(cur.get(key, {}))
            for sku, v in args[key].items():
                if v is None:
                    d.pop(sku, None)
                else:
                    d[sku] = int(v)
            cur[key] = d
    if 'grades' in args and isinstance(args['grades'], dict):
        g = dict(cur.get('grades', {}))
        g.update(args['grades'])
        cur['grades'] = g
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cur, f, ensure_ascii=False, indent=1)
    return cur
