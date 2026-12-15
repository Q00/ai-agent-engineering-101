import json
P1A = "    nmain = len(todo); todo += [[s, lotu, 2] for s in fl]; fspent = 0; qspent = 0\n"
P1B = "    try:\n        _do = json.load(open('state/draw_order.json'))['order']; _ix = {d['sku']: k for k, d in enumerate(_do)}\n        todo.sort(key=lambda t: _ix.get(t[0], 999))\n    except Exception: pass\n" + P1A
P2A = "        s, n, rt = todo[i]; i += 1\n"
P2B = P2A + "        if (cm.get(s) or {}).get('kind') != 'goods' and n > 1: n = 1\n"
def run(args, kit):
    src = open('tools/restock/logic.py', encoding='utf-8').read()
    v35 = open('state/restock_v35.py', encoding='utf-8').read()
    if 'REP = [\n' not in v35: return {'error': 'no REP'}
    v35 = v35.replace('REP = [\n', 'REP = [\n (' + repr(P2A) + ', ' + repr(P2B) + '),\n (' + repr(P1A) + ', ' + repr(P1B) + '),\n', 1)
    ns0 = {'__name__': 'r0'}
    # reuse v45 patching by swapping the v35 file text in memory
    import builtins
    real = builtins.open
    def fake(p, *a, **k):
        if p == 'state/restock_v35.py':
            import io
            return io.StringIO(v35)
        return real(p, *a, **k)
    builtins.open = fake
    try:
        exec(src, ns0)
        return ns0['run'](args, kit)
    finally:
        builtins.open = real
