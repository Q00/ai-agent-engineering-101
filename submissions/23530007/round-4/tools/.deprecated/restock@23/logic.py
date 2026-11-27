import json
AUG = '''
_GK = {}
_DONT = {'G045659e8', 'G0d8316fb'}
def _nb():
    try:
        p = json.load(open('ops/params.json', encoding='utf-8'))
        l = (p.get('depth', {}) or {}).get('no_buy', []) or []
    except Exception:
        l = []
    return _DONT | set(x for x in l if isinstance(x, str))
def _tg():
    try:
        t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    except Exception:
        t = {}
    tt = {}
    for s, q in (t or {}).items():
        try:
            if int(q) > 0: tt[s] = int(q)
        except Exception: pass
    return tt
def _cg(qu):
    return 'gradeC' if any(isinstance(u, dict) and u.get('grade') == 'C' for u in (qu or [])) else None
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
def _cap(s, n, have):
    if s in _nb(): return 0
    tt = _tg()
    if s not in tt: return 0 if s == 'G159be1f8' else n
    m = tt[s] - _hv(have, s) - _GK.get(s, 0)
    return min(int(n), m)
def _fit(left, tot, n):
    if n <= 1 or tot <= 0 or left <= 0: return 0
    k = int(left * 0.95 // (tot / float(n)))
    return min(k, n - 1) if k >= 1 else 0
'''
REP = [
 ("fq = ownfast(args.get('plan') or [], have)", "fq = ownfast(_aug(args.get('plan') or [], have), have)"),
 ("    if fbud <= 0: fq = []\n", "    fq = _ord(fq, have)\n    if fbud <= 0: fq = []\n"),
 ("        s, n, rt = todo[i]; i += 1\n", "        s, n, rt = todo[i]; i += 1\n        n = _cap(s, n, have)\n        if n <= 0: skipped.append([s, 'tgt']); continue\n"),
 ("        bad = None if bad == 'ok' else bad\n", "        bad = None if bad == 'ok' else bad\n        bad = bad or _cg(qu)\n"),
 ("        if not bad and rt in (3, 4) and qspent + tot > fbud: bad = 'fbud'\n", "        if not bad and rt in (3, 4) and qspent + tot > fbud:\n            bad = 'fbud'; k = _fit(fbud - qspent, tot, n)\n            if k > 0:\n                todo.insert(i, [s, k, 4])\n                if i <= nmain: nmain += 1\n"),
 ("            if bad in ('expiry', 'fbud') and n > 3", "            if bad == 'expiry' and n > 3"),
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
    if kit.testing and '_t' in args:
        a = args['_t']; f = ns[a['f']]
        if a['f'] == '_cap': ns['_GK'].update(a.get('gk', {}))
        return {'r': f(*a['a'])}
    return ns['run'](args, kit)
