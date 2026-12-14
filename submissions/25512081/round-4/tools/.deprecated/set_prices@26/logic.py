import json
def run(args, kit):
    try:
        data = json.load(open('prices.json', encoding='utf-8'))
    except Exception:
        data = {}
    for key in ('override', 'median'):
        if args.get(key) is None:
            continue
        d = dict(data.get(key) or {})
        for sku, v in args[key].items():
            if v is None:
                d.pop(sku, None)
            else:
                d[sku] = int(v)
        data[key] = d
    if args.get('grades') is not None:
        data['grades'] = args['grades']
    with open('prices.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return {'ok': True, 'prices': data}
