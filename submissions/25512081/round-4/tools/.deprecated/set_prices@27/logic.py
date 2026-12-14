import json, os

def _load():
    if os.path.exists('prices.json'):
        with open('prices.json', encoding='utf-8') as f:
            return json.load(f)
    return {}

def _merge(cur, new):
    cur = dict(cur or {})
    for k, v in (new or {}).items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[str(k)] = int(v)
    return cur

def run(args, kit):
    args = args or {}
    data = _load()
    ov = _merge(data.get('override', {}), args.get('override'))
    md = _merge(data.get('median', {}), args.get('median'))
    data['override'] = ov
    data['median'] = md
    if args.get('grades') is not None:
        data['grades'] = args['grades']
    if not kit.testing:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': data}
