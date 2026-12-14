import json

def run(args, kit):
    path = 'prices.json'
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    ov = dict(data.get('override', {}))
    md = dict(data.get('median', {}))
    gr = dict(data.get('grades', {}))
    for sku, v in (args.get('override') or {}).items():
        if v is None:
            ov.pop(sku, None)
        else:
            ov[sku] = int(v)
    for sku, v in (args.get('median') or {}).items():
        if v is None:
            md.pop(sku, None)
        else:
            md[sku] = int(v)
    if args.get('grades'):
        gr.update({k: float(x) for k, x in args['grades'].items()})
    data['override'] = ov
    data['median'] = md
    data['grades'] = gr
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
