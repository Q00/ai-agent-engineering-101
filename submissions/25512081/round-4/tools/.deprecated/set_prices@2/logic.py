import json, os

def _load():
    try:
        with open('prices.json', 'r', encoding='utf-8') as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _merge(d, key, changes):
    cur = d.get(key)
    if not isinstance(cur, dict):
        cur = {}
    for k, v in (changes or {}).items():
        if v is None:
            cur.pop(str(k), None)
        else:
            cur[str(k)] = int(v)
    d[key] = cur

def run(args, kit):
    args = args or {}
    d = _load()
    if 'override' in args:
        _merge(d, 'override', args.get('override'))
    if 'median' in args:
        _merge(d, 'median', args.get('median'))
    if isinstance(args.get('grades'), dict):
        g = d.get('grades') if isinstance(d.get('grades'), dict) else {}
        for k, v in args['grades'].items():
            g[str(k)] = float(v)
        d['grades'] = g
    with open('prices.json', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
    return d
