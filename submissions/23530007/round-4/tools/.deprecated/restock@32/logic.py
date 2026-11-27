import json, os, time
AUG = '''
_GK = {}
_RQ = {}
_RD = {}
_DONT = {'G045659e8', 'G0d8316fb', 'G11a4a7fe'}
_MAIN = ('Gab7c8b3d', 'G159be1f8', 'G02f9f99c')
_PRI = ('Gab7c8b3d', 'G02f9f99c', 'G35745411', 'G159be1f8', 'G0011e806')
_EG = 'Gab7c8b3d'; _EGMAX = 8
_HS = []
try:
    _C0 = json.load(open('state/restock_c0.json', encoding='utf-8'))
    if not isinstance(_C0, dict): _C0 = {}
except Exception:
    _C0 = {}
def _pp():
    try: return json.load(open('ops/params.json', encoding='utf-8'))
    except Exception: return {}
def _rl():
    r = _pp().get('restock_lots', {}); r = r if isinstance(r, dict) else {}
    def g(k, d):
        try: return int(r.get(k, d))
        except Exception: return d
    pr = r.get('priority')
    pr = [x for x in pr if isinstance(x, str) and x[:1] == 'G'] if isinstance(pr, list) else []
    return {'mc': max(1, min(18, g('max_calls', 16))), 'lq': max(3, g('lot_qty', 4)), 'xc': max(0, g('max_c_per_lot', 1)), 'pr': pr or list(_PRI)}
def _qm():
    try: return max(1, int((_pp().get('plan', {}) or {}).get('qty_max', 4)))
    except Exception: return 4
def _nb():
    p = _pp(); out = set(_DONT)
    for a, b in (('depth', 'no_buy'), ('depth', 'extra_paused'), ('stock', 'extra_paused')):
        try: l = (p.get(a, {}) or {}).get(b, []) or []
        except Exception: l = []
        if isinstance(l, dict): l = list(l)
        out |= set(x for x in l if isinstance(x, str))
    return out
def _tg():
    try: t = _pp().get('depth', {}).get('targets', {})
    except Exception: t = {}
    tt = {}
    for s, q in (t or {}).items():
        try:
            if int(q) > 0: tt[s] = int(q)
        except Exception: pass
    if _EG in tt: tt[_EG] = min(tt[_EG], _EGMAX)
    return tt
def _half():
    if _HS: return _HS[0]
    out = {'G35745411'}
    for f in ('state/plan.json', 'state/a2a_inv.json'):
        try: d = json.load(open(f, encoding='utf-8'))
        except Exception: continue
        st = [d]; k = 0
        while st and k < 20000:
            x = st.pop(); k += 1
            if isinstance(x, dict):
                if '\\uCF69\\uB098\\uBB3C' in str(x.get('name', '')) and isinstance(x.get('sku'), str): out.add(x['sku'])
                st.extend(v for v in x.values() if isinstance(v, (dict, list)))
            elif isinstance(x, list): st.extend(v for v in x if isinstance(v, (dict, list)))
    _HS.append(out)
    return out
def _hf(s, have, tt=None):
    tt = _tg() if tt is None else tt
    return s in _half() and s in tt and _hv(have, s) * 2 >= tt[s]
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
    now = time.time(); nc = 0
    for u in qu or []:
        if not isinstance(u, dict): continue
        e = _ts(u.get('expires_at'))
        if str(u.get('grade', '')).upper() == 'C' or (e is not None and sh > 0 and (e - now) / (sh * 3600.0) < 0.45): nc += 1
    R = _rl()
    lim = R['xc'] if s in R['pr'] else 0
    return 'gradeC' if nc > lim else None
def _gv(m, g):
    if isinstance(m, dict): m = m.get(g, m.get('*'))
    try: return float(m) if m is not None else None
    except Exception: return None
def _mu(P, s):
    pl = P.get('plan', {}) if isinstance(P.get('plan'), dict) else {}
    ms = pl.get('min_unit_margin_sku'); ms = ms if isinstance(ms, dict) else {}
    try:
        if s in ms: return float(ms[s])
        if s in _rl()['pr']: return 0.0
        return float(pl.get('min_unit_margin', 0.06))
    except Exception: return 0.06
def _mg(qu, lp, s, P=None):
    P = _pp() if P is None else (P or {})
    try: lp = float(lp)
    except Exception: return None
    if lp <= 0 or not qu: return None
    pr = P.get('price', {}) if isinstance(P.get('price'), dict) else {}
    mu = _mu(P, s)
    ma = pr.get('match'); av = pr.get('market_avg')
    thin = 0; n = 0
    for u in qu:
        if not isinstance(u, dict): continue
        g = str(u.get('grade', '')).upper(); n += 1
        r = MG.get(g, 0.6)
        v = _gv(ma.get(s) if isinstance(ma, dict) else ma, g)
        if v and v > 0: r = min(r, v)
        a = _gv(av.get(s) if isinstance(av, dict) else None, g)
        if a and a > 0: r = min(r, a / lp)
        e = int(lp * r)
        try: c = float(u.get('cost') or 0)
        except Exception: c = 0.0
        if e - e // 100 - 210 - c < e * mu: thin += 1
    return 'margin' if n and thin * 2 >= n else None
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
        if s in nb or _hf(s, have, tt): continue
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
        if s in nb or _hf(s, have, tt): continue
        if s == 'G159be1f8' and s not in tt: continue
        if s in tt and h >= tt[s]: continue
        r = h / float(tt[s]) if s in tt else 1.0
        keep.append((0 if r < 0.25 else 1, r, len(keep), x))
    keep.sort(key=lambda k: k[:3])
    return [k[3] for k in keep]
def _cap(s, n, have, rt=3):
    if s in _nb(): return 0
    tt = _tg(); R = _rl(); pr = s in R['pr']
    if not pr and _hf(s, have, tt): return 0
    if s not in tt: m = 0 if (s == 'G159be1f8' and not pr) else int(n)
    else: m = min(int(n), tt[s] - _hv(have, s) - _GK.get(s, 0))
    if s == _EG: m = min(m, _EGMAX - _hv(have, s) - _GK.get(s, 0))
    if s in tt or rt in (3, 4): m = min(m, _qm())
    if pr and m > 0: m = min(R['lq'], max(3, m))
    return m
def _prio(fq, have):
    R = _rl(); nb = _nb()
    return [[s, R['lq'], 3] for s in R['pr'] if s not in nb] + [x for x in fq if x[0] not in R['pr']]
def _more(have, nq=0):
    R = _rl(); nb = _nb(); out = []
    if nq >= R['mc']: return out
    for s in R['pr']:
        k = _RD.get(s, 0)
        if s in nb or k >= 2 or _cap(s, 4, have, 3) <= 0: continue
        _RD[s] = k + 1; out.append([s, 3 if k % 2 == 0 else 4, 3])
    return out
def _rq(s, n):
    if s in _rl()['pr']: return (3 if n >= 4 else 4), 3
    return 2, 2
def _fit(left, tot, n):
    if n <= 1 or tot <= 0 or left <= 0: return 0
    k = int(left * 0.95 // (tot / float(n)))
    return min(k, n - 1) if k >= 1 else 0
'''
REP = [
 ("fq = ownfast(args.get('plan') or [], have)", "fq = ownfast(_aug(args.get('plan') or [], have), have)"),
 ("    if fbud <= 0: fq = []\n", "    fq = _prio(_ord(fq, have), have)\n    if fbud <= 0: fq = []\n"),
 ("    while i < len(todo) and nq < 15:", "    while i < len(todo) and nq < _rl()['mc']:"),
 ("        if i < nmain and nq >= 15 - len(fl): i = nmain", "        if i < nmain and nq >= _rl()['mc'] - len(fl): i = nmain"),
 ("        if i >= len(todo): break\n", "        if i >= len(todo): todo += _more(have, nq)\n        if i >= len(todo): break\n"),
 ("        s, n, rt = todo[i]; i += 1\n", "        s, n, rt = todo[i]; i += 1\n        n = _cap(s, n, have, rt)\n        if n <= 0: skipped.append([s, 'tgt']); continue\n"),
 ("        bad = None if bad == 'ok' else bad\n", "        bad = None if bad == 'ok' else bad\n        if bad == 'grade' or bad == 'gradeC': bad = None\n        bad = _cg(qu, x, s) or bad\n        if not bad: bad = _mg(qu, lp, s)\n"),
 ("        if not bad and rt in (3, 4) and qspent + tot > fbud: bad = 'fbud'\n", "        if not bad and rt in (3, 4) and qspent + tot > fbud:\n            bad = 'fbud'; k = _fit(fbud - qspent, tot, n)\n            if k > 0:\n                todo.insert(i, [s, k, 4])\n                if i <= nmain: nmain += 1\n"),
 ("            if bad in ('expiry', 'fbud') and n > 3", "            if bad == 'expiry' and n > 3"),
 ("        if bad:\n            skipped.append([s, n, bad]);", "        if bad == 'gradeC' and _RQ.get(s, 0) < _rq(s, n)[1]:\n            _RQ[s] = _RQ.get(s, 0) + 1; todo.insert(i, [s, _rq(s, n)[0], rt if rt in (3, 4) else 1])\n            if i <= nmain: nmain += 1\n        if bad:\n            skipped.append([s, n, bad]);"),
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
