import json, os
def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def run(args, kit):
    args = args or {}
    dry = bool(args.get('dry', False))
    p = _load()
    ov = dict(p.get('override') or {})
    md = dict(p.get('median') or {})
    for k, v in (args.get('override') or {}).items():
        if v is None:
            ov.pop(k, None)
        else:
            ov[k] = int(v)
    for k, v in (args.get('median') or {}).items():
        if v is None:
            md.pop(k, None)
        else:
            md[k] = int(v)
    p['override'] = ov
    p['median'] = md
    if args.get('grades'):
        p['grades'] = args['grades']
    if not dry:
        with open('prices.json.tmp', 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace('prices.json.tmp', 'prices.json')
    return {'ok': True, 'prices': p, 'dry': dry}
