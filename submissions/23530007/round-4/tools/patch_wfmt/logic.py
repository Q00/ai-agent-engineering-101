import os, json
P = 'state/shop_a2a_v30.py'
B = 'state/shop_a2a_v30_bak_wfmt.py'
O1 = "def _fmt(name, g, e, price, goods, cap=0):"
O2 = "    if goods:\n        p.append('\ubcf4\uc99d\uc5c6\uc74c')\n"
O3 = "_fmt(name, g, _lexp(whole), price, goods, cap)"
O4 = "_exp(j), pr, goods, cap)"
ADD = '''

def _whs(sku):
    try:
        import json as _j
        w = _j.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku') or {}
        v = w.get(str(sku)) if isinstance(w, dict) else None
        if isinstance(v, dict):
            v = v.get('hours')
        return int(v or 0)
    except Exception:
        return 0
'''

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if '_whs(' in src:
        return {'ok': True, 'already': True}
    for o in (O1, O2, O3, O4):
        if src.count(o) != 1:
            return {'ok': False, 'patch_point': o[:40], 'count': src.count(o)}
    new = src.replace(O1, "def _fmt(name, g, e, price, goods, cap=0, sku=''):")
    new = new.replace(O2, "    wh = _whs(sku)\n    if wh:\n        p.append('%d\uc2dc\uac04 \ubcf4\uc99d' % wh)\n    elif goods:\n        p.append('\ubcf4\uc99d\uc5c6\uc74c')\n")
    new = new.replace(O3, "_fmt(name, g, _lexp(whole), price, goods, cap, sku)")
    new = new.replace(O4, "_exp(j), pr, goods, cap, str(c.get('item') or c.get('sku') or ''))")
    new += ADD
    compile(new, P, 'exec')
    ns = {}
    exec(new, ns)
    ns['_whs'] = lambda s: 72 if s == 'GW' else 0
    a = ns['_fmt']('\ub0c9\uc7a5\uace0', 'A', '', '900,000', False, 0, 'GW')
    b = ns['_fmt']('\ub2e4\ub9ac\ubbf8', 'B', '', '20,000', True, 0, 'GX')
    c = ns['_fmt']('\uc300', 'A', '3\uc77c', '20,000', False, 0)
    ok = '72\uc2dc\uac04 \ubcf4\uc99d' in a and '\ubcf4\uc99d\uc5c6\uc74c' not in a and b.endswith('\ubcf4\uc99d\uc5c6\uc74c') and '\ubcf4\uc99d' not in c
    out = {'ok': ok, 'samples': [a, b, c]}
    if not ok or not args.get('apply') or kit.testing:
        out['written'] = False
        return out
    open(B, 'w', encoding='utf-8').write(src)
    t = P + '.tmp'
    open(t, 'w', encoding='utf-8').write(new)
    os.replace(t, P)
    out['written'] = True
    return out
