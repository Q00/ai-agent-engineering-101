import json

def _load():
    try:
        with open('prices.json', encoding='utf-8') as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault('override', {})
    d.setdefault('median', {})
    d.setdefault('grades', {})
    return d

def _merge(dst, src):
    for k, v in (src or {}).items():
        if v is None:
            dst.pop(str(k), None)
        else:
            dst[str(k)] = int(v)

def run(args, kit):
    d = _load()
    _merge(d['override'], args.get('override'))
    _merge(d['median'], args.get('median'))
    if isinstance(args.get('grades'), dict):
        for k, v in args['grades'].items():
            d['grades'][str(k)] = float(v)
    with open('prices.json', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'prices': d}
