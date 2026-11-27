import json
AUG = '''
def _hv(have, s):
    try:
        v = have.get(s, 0) if isinstance(have, dict) else 0
        if isinstance(v, (list, tuple)): return len(v)
        if isinstance(v, dict): return int(v.get('n', v.get('qty', 0)) or 0)
        return int(v or 0)
    except Exception:
        return 0
def _aug(plan, have):
    try:
        t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    except Exception:
        t = {}
    tt = {}
    for s, q in (t or {}).items():
        try: tt[s] = int(q)
        except Exception: pass
    dl = []
    for s, q in tt.items():
        d = q - _hv(have, s)
        if d > 0: dl.append((d, s, q))
    dl.sort(reverse=True)
    out = [{'sku': s, 'qty': q, 'fast': True} for d, s, q in dl]
    for p in plan or []:
        if isinstance(p, dict) and p.get('sku') in tt:
            continue
        out.append(p)
    return out
'''
OLD = "fq = ownfast(args.get('plan') or [], have)"
NEW = "fq = ownfast(_aug(args.get('plan') or [], have), have)"
RESTOCK_BASE = 1
def run(args, kit):
    src = open('state/restock_base.py', encoding='utf-8').read()
    if OLD not in src:
        return {'error': 'patch point missing'}
    src = src.replace(OLD, NEW) + AUG
    ns = {'__name__': 'rb'}
    exec(src, ns)
    if kit.testing and '_aug' in args:
        a = args['_aug']
        return {'aug': ns['_aug'](a['plan'], a['have'])}
    return ns['run'](args, kit)