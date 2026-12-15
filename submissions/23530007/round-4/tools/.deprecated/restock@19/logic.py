import json
AUG = '''
def _aug(plan, have):
    try:
        t = json.load(open('ops/params.json', encoding='utf-8')).get('depth', {}).get('targets', {})
    except Exception:
        t = {}
    out = []; seen = set()
    for p in plan or []:
        if isinstance(p, dict) and p.get('sku') in t:
            q = max(int(p.get('qty', 0) or 0), int(t[p['sku']])); out.append({'sku': p['sku'], 'qty': q, 'fast': True}); seen.add(p['sku'])
        else:
            out.append(p)
    for s, q in t.items():
        if s not in seen:
            try: out.append({'sku': s, 'qty': int(q), 'fast': True})
            except Exception: pass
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