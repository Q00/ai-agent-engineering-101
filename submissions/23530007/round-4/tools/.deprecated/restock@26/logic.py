import json, os, time
AUG = '''
_GK = {}
_RQ = {}
_DONT = {'G045659e8', 'G0d8316fb'}
_MAIN = ('Gab7c8b3d', 'G159be1f8', 'G02f9f99c')
try:
    _C0 = json.load(open('state/restock_c0.json', encoding='utf-8'))
    if not isinstance(_C0, dict): _C0 = {}
except Exception:
    _C0 = {}
_OLD = set()
def _pp():
    try: return json.load(open('ops/params.json', encoding='utf-8'))
    except Exception: return {}
def _qm():
    try: return max(1, int((_pp().get('plan', {}) or {}).get('qty_max', 4)))
    except Exception: return 4
def _nb():
    try: l = (_pp().get('depth', {}) or {}).get('no_buy', []) or []
    except Exception: l = []
    return _DONT | set(x for x in l if isinstance(x, str))
def _tg():
    try: t = _pp().get('depth', {}).get('targets', {})
    except Exception: t = {}
    tt = {}
    for s, q in (t or {}).items():
        try:
            if int(q) > 0: tt[s] = int(q)
        except Exception: pass
    return tt
def _ts(v):
    if isinstance(v, (int, float)): return float(v)
    try: return float(v)
    except Exception: pass
    try:
        import datetime
        return datetime.datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    except Exception: return None
def _cg(qu, x=None, s=None):
    x = x if isinstance(x, dict) else {}
    try: sh = float(x.get('shelf_hours'))
    except Exception: sh = 0.0
    now = time.time()
    for u in qu or []:
        if not isinstance(u, dict): continue
        if str(u.get('grade', '')).upper() == 'C': return 'gradeC'
        e = _ts(u.get('expires_at'))
        if e is not None and sh > 0 and (e - now) / (sh * 3600.0) < 0.45: return 'gradeC'
    return None
def _mg(qu, x, s, pp=None):
    pp = _pp() if pp is None else pp
    pp = pp if isinstance(pp, dict) else {}
    x = x if isinstance(x, dict) else {}
    try: lp = int(x.get('list_price') or 0)
    except Exception: lp = 0
    us = [u for u in qu or [] if isinstance(u, dict)]
    if lp <= 0 or not us: return None
    try: mm = float((pp.get('plan', {}) or {}).get('min_unit_margin', 0.06))
    except Exception: mm = 0.06
    pr = pp.get('price', {}) or {}
    mt = pr.get('match'); av = pr.get('market_avg')
    pm = mt.get(s) if isinstance(mt, dict) else mt
    pa = av.get(s) if isinstance(av, dict) else None
    nb = 0
    for u in us:
        g = str(u.get('grade', '')).upper(); r = MG.get(g, 0.58)
        for v, d in ((pm, 1.0), (pa, float(lp))):
            if isinstance(v, dict): v = v.get(g, v.get('*'))
            try:
                if v is not None and float(v) > 0: r = min(r, float(v) / d)
            except Exception: pass
        e = int(lp * r)
        try: c = int(u.get('cost') or 0)
        except Exception: c = 0
        if e - e // 100 - 210 - c < e * mm: nb += 1
    return 'margin' if nb * 2 >= len(us) else None
def _hv(have, s):
    try:
        v = have.get(s, 0) if isinstance(have, dict) else 0
        if isinstance(v, (list, tuple)): return len(v)
        if isinstance(v, dict): return int(v.get('n', v.get('qty', 0)) or 0)
        return int(v or 0)
    except Exception:
        return 0
def _aug(plan, have):
    tt = _tg(); nb = _nb(); dl = []
    for s, q in tt.items():
        if s in nb: continue
        h = _hv(have, s)
        if q - h > 0: dl.append((h / float(q), s, q))
    dl.sort()
    out = [{'sku': s, 'qty': q, 'fast': True} for r, s, q in dl]
    for p in plan or []:
        if isinstance(p, dict) and (p.get('sku') in tt or p.get('sku') in nb or p.get('sku') == 'G159be1f8'): continue
        out.append(p)
    return out
def _ord(fq, have):
    tt = _tg(); nb = _nb(); keep = []
    for x in fq:
        s = x[0]; h = _hv(have, s)
        if s in nb: continue
        if s == 'G159be1f8' and s not in tt: continue
        if s in tt and h >= tt[s]: continue
        r = h / float(tt[s]) if s in tt else 1.0
        keep.append((0 if r < 0.25 else 1, r, len(keep), x))
    keep.sort(key=lambda k: k[:3])
    return [k[3] for k in keep]
def _cap(s, n, have, rt=3):
    if s in _nb(): return 0
    tt = _tg()
    if s not in tt: m = 0 if s == 'G159be1f8' else int(n)
    else: m = min(int(n), tt[s] - _hv(have, s) - _GK.get(s, 0))
    if s in tt or rt in (3, 4): m = min(m, _qm())
    return m
def _fit(left, tot, n):
    if n <= 1 or tot <= 0 or left <= 0: return 0
    k = int(left * 0.95 // (tot / float(n)))
    return min(k, n - 1) if k >= 1 else 0
'''
REP = [
 ("fq = ownfast(args.get('plan') or [], have)", "fq = ownfast(_aug(args.get('plan') or [], have), have)"),
 ("    if fbud <= 0: fq = []\n", "    fq = _ord(fq, have)\n    if fbud <= 0: fq = []\n"),
 ("        s, n, rt = todo[i]; i += 1\n", "        s, n, rt = todo[i]; i += 1\n        n = _cap(s, n, have, rt)\n        if n <= 0: skipped.append([s, 'tgt']); continue\n"),
 ("        bad = None if bad == 'ok' else bad\n", "        bad = None if bad == 'ok' else bad\n        bad = _cg(qu, x, s) or bad\n        bad = bad or _mg(qu, x, s)\n"),
 ("        if not bad and rt in (3, 4) and qspent + tot > fbud: bad = 'fbud'\n", "        if not bad and rt in (3, 4) and qspent + tot > fbud:\n            bad = 'fbud'; k = _fit(fbud - qspent, tot, n)\n            if k > 0:\n                todo.insert(i, [s, k, 4])\n                if i <= nmain: nmain += 1\n"),
 ("            if bad in ('expiry', 'fbud') and n > 3", "            if bad == 'expiry' and n > 3"),
 ("        if bad:\n            skipped.append([s, n, bad]);", "        if bad == 'gradeC' and _RQ.get(s, 0) < 2:\n            _RQ[s] = _RQ.get(s, 0) + 1; todo.insert(i, [s, 2, rt if rt in (3, 4) else 1])\n            if i <= nmain: nmain += 1\n        if bad:\n            skipped.append([s, n, bad]);"),
 ("log(kit, {'t': int(time.time()), 'sku': s, 'qty': n, 'total': tot, 'took': ok", "_GK.__setitem__(s, _GK.get(s, 0) + (n if ok else 0)) or log(kit, {'t': int(time.time()), 'sku': s, 'qty': n, 'total': tot, 'took': ok"),
]
RESTOCK_BASE = 1
def run(args, kit):
    src = open('state/restock_base.py', encoding='utf-8').read()
    for a, b in REP:
        if a not in src:
            return {'error': 'patch point missing', 'at': a[:60]}
        src = src.replace(a, b)
    src += AUG
    ns = {'__name__': 'rb'}
    exec(src, ns)
    if kit.testing and '_src' in args:
        return {'r': all(x in src for x in args['_src'])}
    if kit.testing and '_t' in args:
        a = args['_t']; f = ns[a['f']]
        if a['f'] == '_cap': ns['_GK'].update(a.get('gk', {}))
        return {'r': f(*a['a'])}
    res = ns['run'](args, kit)
    if isinstance(res, dict) and res.get('quotes'):
        c0 = dict(ns['_C0'])
        bt = res.get('bought') or []
        tried = {x[0] for x in (res.get('skipped') or []) if x} | {b[0] for b in bt}
        got = {b[0] for b in bt if len(b) > 3 and b[3]}
        for s in ns['_MAIN']:
            if s in tried:
                c0[s] = 0 if s in got else int(c0.get(s, 0) or 0) + 1
        res['c0'] = c0
        if not kit.testing:
            try:
                tmp = 'state/restock_c0.json.tmp'
                json.dump(c0, open(tmp, 'w', encoding='utf-8')); os.replace(tmp, 'state/restock_c0.json')
            except Exception: pass
    return res
