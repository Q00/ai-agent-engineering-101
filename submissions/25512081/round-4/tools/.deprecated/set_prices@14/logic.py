import json, os

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ('override', 'median'):
        incoming = args.get(key)
        if incoming is None:
            continue
        cur = data.get(key) or {}
        if not isinstance(cur, dict):
            cur = {}
        for sku, val in incoming.items():
            if val is None:
                cur.pop(sku, None)
            else:
                cur[sku] = int(val)
        data[key] = cur
    if args.get('grades') is not None:
        data['grades'] = args['grades']
    if kit.testing:
        return {'ok': True, 'prices': data}
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return {'ok': True, 'prices': data}
