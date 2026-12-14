OLD = "        if str(u.get('grade', '')).upper() == 'C' or (e is not None and sh > 0 and (e - now) / (sh * 3600.0) < 0.45): nc += 1"
NEW = "        if _AO(u, x, s) or (e is not None and sh > 0 and (e - now) / (sh * 3600.0) < _FMIN(s)) or ((e is None or sh <= 0) and str(u.get('grade', '')).upper() == 'C'): nc += 1"
FDEF = '''def _AO(u, x, s=None):
    try:
        bg = x.get('_bg')
        ok = x.get('_cok')
        if bg is None or ok is None:
            import json as _j
            P = _j.load(open('ops/params.json', encoding='utf-8'))
            pl = P.get('plan') or {}
            if bg is None: bg = pl.get('buy_grades_food')
            if ok is None: ok = pl.get('buy_c_ok_sku')
        if not isinstance(bg, list) or not bg: return False
        sk = s or u.get('sku') or x.get('sku')
        if isinstance(ok, list) and sk and sk in ok: return False
        lp = float(x.get('list_price') or u.get('list_price') or 0)
        if lp <= 0 or lp >= 30000: return False
        return str(u.get('grade', '')).upper() not in [str(g).upper() for g in bg]
    except Exception:
        return False
def _FMIN(s):
    d = 0.45
    try:
        import json as _j
        P = _j.load(open('ops/params.json', encoding='utf-8'))
        rl = P.get('restock_lots') if isinstance(P, dict) else None
        rl = rl if isinstance(rl, dict) else {}
        try: d = float(rl.get('fresh_min_default', d))
        except Exception: d = 0.45
        fm = rl.get('fresh_min') if isinstance(rl.get('fresh_min'), dict) else {}
        if s and s in fm: return float(fm[s])
    except Exception: pass
    return d
def _cg(qu, x=None, s=None):'''
RA = "            if bad in ('expiry', 'fbud') and n > 3 and rt in (0, 3):\n"
RB = "            if bad == 'gradeC' and n > 1:\n                todo.insert(i, [s, max(1, n // 2), rt])\n                if i <= nmain: nmain += 1\n" + RA

def run(args, kit):
    src = open('state/restock_v35.py', encoding='utf-8').read()
    if OLD not in src or 'def _cg(qu, x=None, s=None):' not in src or 'REP = [\n' not in src:
        return {'error': 'v45 patch point missing'}
    src = src.replace(OLD, NEW, 1).replace('def _cg(qu, x=None, s=None):', FDEF, 1)
    src = src.replace('REP = [\n', 'REP = [\n (' + repr(RA) + ', ' + repr(RB) + '),\n', 1)
    ns = {'__name__': 'rw'}
    exec(src, ns)
    return ns['run'](args, kit)