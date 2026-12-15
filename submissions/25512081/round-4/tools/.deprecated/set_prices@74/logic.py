import json

def _load(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def _merge(base, add):
    out = dict(base or {})
    for k, v in (add or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = int(v)
    return out

def run(args, kit):
    pj = _load('prices.json')
    pj['override'] = _merge(pj.get('override'), args.get('override'))
    pj['median'] = _merge(pj.get('median'), args.get('median'))
    grades = args.get('grades')
    if isinstance(grades, dict):
        pj['grades'] = grades
    dry = bool(args.get('dry'))
    if not dry:
        with open('prices.json', 'w', encoding='utf-8') as f:
            json.dump(pj, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'dry': dry, 'prices': pj}
