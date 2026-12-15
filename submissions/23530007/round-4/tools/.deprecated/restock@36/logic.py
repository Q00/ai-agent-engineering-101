import time
def run(args, kit):
    src = open('state/restock_v35.py', encoding='utf-8').read()
    a = "(e - now) / (sh * 3600.0) < 0.45"
    if a not in src:
        return {'error': 'patch point missing'}
    src = src.replace(a, "(e - now) / (sh * 3600.0) < _fm(s)")
    fm = "def _fm(s):\n    try:\n        r = _pp().get('restock_lots', {}) or {}\n        fm = r.get('fresh_min', {}) or {}\n        return float(fm.get(s, r.get('fresh_min_default', 0.45)))\n    except Exception: return 0.45\ndef _cg("
    if "def _cg(" not in src:
        return {'error': 'no _cg'}
    src = src.replace("def _cg(", fm, 1)
    ns = {'__name__': 'rw'}
    exec(src, ns)
    return ns['run'](args, kit)