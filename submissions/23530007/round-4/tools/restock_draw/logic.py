import json
P1A = "    nmain = len(todo); todo += [[s, lotu, 2] for s in fl]; fspent = 0; qspent = 0\n"
P1B = "    try:\n        _do = json.load(open('state/draw_order.json'))['order']; _ix = {d['sku']: k for k, d in enumerate(_do)}\n        _have = {t[0] for t in todo}\n        for d in _do:\n            if d.get('must') and d['sku'] not in _have and d['sku'] not in _nb(): todo.append([d['sku'], int(d.get('need') or 1), 0])\n        todo.sort(key=lambda t: _ix.get(t[0], 999))\n    except Exception: pass\n" + P1A
P2A = "        s, n, rt = todo[i]; i += 1\n"
P2B = P2A + "        if (cm.get(s) or {}).get('kind') != 'goods' and n > 1 and s not in _MUST and s not in _RTY: n = 1\n        if s in _RTY and _RT.get(s, 0) == 0 and _GT.get(s, 0) == 0 and (cm.get(s) or {}).get('kind') != 'goods': n = 2\n"
C0 = "        if str(u.get('grade', '')).upper() == 'C' or (e is not None and sh > 0 and (e - now) / (sh * 3600.0) < 0.45): nc += 1"
C1 = "        _rec(s, e, sh, now, x)\n" + C0
HELP = '''_RT = {}
def _must():
    try: return {d['sku'] for d in json.load(open('state/draw_order.json'))['order'] if d.get('must')}
    except Exception: return set()
_MUST = _must()
def _rty():
    try: return {d['sku']: int(d.get('retry') or d.get('need') or 1) for d in json.load(open('state/draw_order.json'))['order'] if str(d.get('need_grade', '')).upper() != 'A'}
    except Exception: return {}
_RTY = _rty()
_GT = {}
def _nd():
    try: return {d['sku']: int(d.get('need') or 1) for d in json.load(open('state/draw_order.json'))['order']}
    except Exception: return {}
_ND = _nd()
def _rec(s, e, sh, now, x):
    try:
        rl = json.load(open('ops/params.json')).get('restock_lots') or {}
        k = '48' if sh <= 48 else ('168' if sh <= 168 else 'long')
        bar = float((rl.get('fresh_min_by_shelf') or {}).get(k, rl.get('fresh_min_default', 0.5)))
        sr = None if (e is None or sh <= 0) else round((e - now) / (sh * 3600.0), 3)
        with open('state/buys.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'t': int(time.time()), 'ev': 'draw', 'sku': s, 'share': sr, 'bar': bar, 'must': s in _MUST}) + chr(10))
    except Exception: pass
def _cg('''
NA = "def _NA():\n    try: return {d['sku'] for d in json.load(open('state/draw_order.json'))['order'] if str(d.get('need_grade', '')).upper() == 'A'}\n    except Exception: return set()\n"
R0 = "    return 'gradeC' if nc > 0 else None\n"
R1 = "    try:\n        if s in _NA() and any(isinstance(u, dict) and str(u.get('grade', '')).upper() != 'A' for u in qu or []): return 'grade_A'\n    except Exception: pass\n" + R0
RA = "            skipped.append([s, n, bad]); log(kit, {'t': int(time.time()), 'sku': s, 'qty': n, 'took': False, 'why': bad})\n"
RB = RA + "            if s in _RTY and (str(bad).startswith('gradeC') or 'expiry' in str(bad) or 'margin' in str(bad)) and _RT.get(s, 0) < _RTY[s] and nq < 10:\n                _RT[s] = _RT.get(s, 0) + 1; todo.insert(i, [s, [2, 1, 3, 4][min(_RT[s], 3)], 0])\n                if i <= nmain: nmain += 1\n                continue\n            if s in _MUST and s not in _RTY and bad not in ('winmax', 'money', 'grade_A') and _RT.get(s, 0) < 3:\n                _RT[s] = _RT.get(s, 0) + 1; todo.insert(i, [s, [2, 1, 3][_RT[s] - 1], 0])\n                if i <= nmain: nmain += 1\n                continue\n"
RC0 = "        if rt == 2: fspent += tot\n"
RC1 = "        _GT[s] = _GT.get(s, 0) + 1\n        if s in _RTY and (cm.get(s) or {}).get('kind') != 'goods' and _ND.get(s, 1) - have.get(s, 0) - _GT[s] > 0 and nq < 10:\n            todo.insert(i, [s, 2, 0])\n            if i <= nmain: nmain += 1\n" + RC0
X = [
 ("        if not bad and gain < mgain: bad = 'gain%d' % gain\n", "        if not bad and gain < mgain and s not in _MUST: bad = 'gain%d' % gain\n"),
 ("        if not bad: bad = _mg(qu, lp, s)\n", "        if not bad and s not in _MUST: bad = _mg(qu, lp, s)\n"),
 ("        n = _cap(s, n, have, rt)\n", "        n = n if (s in _MUST and s not in _nb()) else _cap(s, n, have, rt)\n"),
 ("            if g != 'go': skipped.append([s, g]); break\n", "            if g != 'go' and s not in _MUST: skipped.append([s, g]); break\n"),
 ("'gain': gain, 'filler'", "'gain': gain, 'must': s in _MUST, 'filler'"),
 (RA, RB),
 (RC0, RC1),
]
def run(args, kit):
    v35 = open('state/restock_v35.py', encoding='utf-8').read()
    tail = ']\nRESTOCK_BASE = 1'
    if 'REP = [\n' not in v35 or C0 not in v35 or 'def _cg(' not in v35 or tail not in v35 or R0 not in v35: return {'error': 'no REP'}
    if not kit.testing: v35 = v35.replace(C0, C1, 1)
    v35 = v35.replace(R0, R1, 1)
    v35 = v35.replace('def _cg(', HELP, 1)
    v35 = v35.replace('def _cg(', NA + 'def _cg(', 1)
    v35 = v35.replace('REP = [\n', 'REP = [\n (' + repr(P2A) + ', ' + repr(P2B) + '),\n (' + repr(P1A) + ', ' + repr(P1B) + '),\n', 1)
    v35 = v35.replace(tail, ''.join(' (' + repr(a) + ', ' + repr(b) + '),\n' for a, b in X) + tail, 1)
    src = open('tools/restock/logic.py', encoding='utf-8').read()
    ns0 = {'__name__': 'r0'}
    import builtins, io
    real = builtins.open
    def fake(p, *a, **k):
        if p == 'state/restock_v35.py': return io.StringIO(v35)
        return real(p, *a, **k)
    builtins.open = fake
    try:
        exec(src, ns0)
        return ns0['run'](args, kit)
    finally:
        builtins.open = real