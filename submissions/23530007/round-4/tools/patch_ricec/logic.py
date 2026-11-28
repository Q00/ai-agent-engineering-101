import os, time
OLD = "units = [u for u in units if str(u.get('grade')).upper() != 'C']; sc = []"
NEW = "units = [u for u in units if str(u.get('grade')).upper() != 'C' or _ricec(u, now)]; sc = []"
ADD = '''

def _ricec(u, now=None):
    try:
        import json as _j, time as _tm
        now = now or _tm.time()
        P = _j.load(open('ops/params.json', encoding='utf-8'))
        cs = (P.get('clear') or {}).get('c_sell_sku') or {}
        if not isinstance(cs, dict) or str(u.get('sku')) not in cs: return False
        if str(u.get('grade')).upper() != 'C': return False
        try: mh = float(cs.get('min_left_h', 120))
        except Exception: mh = 120.0
        e = _t(u.get('expires_at'))
        if e is None: return False
        try:
            ct = _t(((P.get('endgame') or {}).get('close_ts')))
            if ct: e = min(e, ct)
        except Exception: pass
        return (e - now) / 3600.0 >= mh
    except Exception:
        return False
'''
P = 'state/a2a_new_v11.py'

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if '_ricec(u, now)' in src:
        return {'ok': True, 'note': 'already patched'}
    n = src.count(OLD)
    if n != 1:
        return {'ok': False, 'error': 'patch point count %d' % n}
    new = src.replace(OLD, NEW) + ADD
    compile(new, P, 'exec')
    ns = {'__name__': 'chk'}
    exec(new, ns)
    if '_t' not in ns:
        return {'ok': False, 'error': 'no _t in source'}
    now = time.time()
    f = ns['_ricec']
    chk = {
        'rice_c_200h': f({'sku': 'G3c4127d8', 'grade': 'C', 'expires_at': now + 200 * 3600}, now),
        'rice_c_50h': f({'sku': 'G3c4127d8', 'grade': 'C', 'expires_at': now + 50 * 3600}, now),
        'other_c': f({'sku': 'Gzzzzzzzz', 'grade': 'C', 'expires_at': now + 500 * 3600}, now),
        'rice_b': f({'sku': 'G3c4127d8', 'grade': 'B', 'expires_at': now + 500 * 3600}, now)}
    good = chk['rice_c_200h'] and not chk['rice_c_50h'] and not chk['other_c'] and not chk['rice_b']
    if not good:
        return {'ok': False, 'error': 'self-check failed', 'chk': chk}
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_ricec.py', 'w', encoding='utf-8').write(src)
        tmp = P + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(new)
        os.replace(tmp, P)
        return {'ok': True, 'applied': True, 'chk': chk}
    return {'ok': True, 'applied': False, 'chk': chk}
