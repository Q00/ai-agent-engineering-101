import json

def run(args, kit):
    try:
        with open('prices.json', encoding='utf-8') as f:
            cur = json.load(f)
    except Exception:
        cur = {}
    dry = bool(args.get('dry'))
    for key in ('override', 'median'):
        ch = args.get(key) or {}
        tgt = cur.setdefault(key, {})
        for sku, v in ch.items():
            if v is None:
                tgt.pop(sku, None)
            else:
                tgt[sku] = int(v)
    if isinstance(args.get('grades'), dict):
        cur.setdefault('grades', {}).update(args['grades'])
    if not dry:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': cur}
