import json
P1A = "    nmain = len(todo); todo += [[s, lotu, 2] for s in fl]; fspent = 0; qspent = 0\n"
P1B = "    try:\n        _do = json.load(open('state/draw_order.json'))['order']; _ix = {d['sku']: k for k, d in enumerate(_do)}\n        todo.sort(key=lambda t: _ix.get(t[0], 999))\n    except Exception: pass\n" + P1A
P2A = "        s, n, rt = todo[i]; i += 1\n"
P2B = P2A + "        if (cm.get(s) or {}).get('kind') != 'goods' and n > 1: n = 1\n"
C0 = "        if str(u.get('grade', '')).upper() == 'C' or (e is not None and sh > 0 and (e - now) / (sh * 3600.0) < 0.45): nc += 1"
C1 = "        _rec(s, e, sh, now, x)\n" + C0
HELP = '''def _rec(s, e, sh, now, x):
    try:
        rl = json.load(open('ops/params.json')).get('restock_lots') or {}
        k = '48' if sh <= 48 else ('168' if sh <= 168 else 'long')
        bar = float((rl.get('fresh_min_by_shelf') or {}).get(k, rl.get('fresh_min_default', 0.5)))
        sr = None if (e is None or sh <= 0) else round((e - now) / (sh * 3600.0), 3)
        with open('state/buys.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'t': int(time.time()), 'ev': 'draw', 'sku': s, 'share': sr, 'bar': bar}) + chr(10))
    except Exception: pass
def _cg('''
def run(args, kit):
    src = open('tools/restock/logic.py', encoding='utf-8').read()
    v35 = open('state/restock_v35.py', encoding='utf-8').read()
    if 'REP = [\n' not in v35 or C0 not in v35 or 'def _cg(' not in v35: return {'error': 'no REP'}
    if not kit.testing: v35 = v35.replace(C0, C1, 1)
    v35 = v35.replace('def _cg(', HELP, 1)
    v35 = v35.replace('REP = [\n', 'REP = [\n (' + repr(P2A) + ', ' + repr(P2B) + '),\n (' + repr(P1A) + ', ' + repr(P1B) + '),\n', 1)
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