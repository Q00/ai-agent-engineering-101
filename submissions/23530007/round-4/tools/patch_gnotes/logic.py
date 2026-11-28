import os, json
P = 'state/shop_a2a_v30.py'
OLD = "    wh = _whs(sku)\n    if wh:\n        p.append('%d시간 보증' % wh)\n    elif goods:\n        p.append('보증없음')\n"
NEW = "    gn = _gns(sku)\n    wh = _whs(sku)\n    if gn:\n        p.append(gn)\n    elif wh:\n        p.append('%d시간 보증' % wh)\n    elif goods:\n        p.append('보증없음')\n"
ADD = '''

def _gns(sku):
    try:
        import json as _j
        w = _j.load(open('ops/params.json', encoding='utf-8')).get('goods_note') or {}
        v = w.get(str(sku)) if isinstance(w, dict) else None
        return v.strip() if isinstance(v, str) else ''
    except Exception:
        return ''
'''

def run(args, kit):
    if not os.path.exists(P):
        return {'ok': False, 'err': 'missing ' + P}
    src = open(P, encoding='utf-8').read()
    if 'def _gns(' in src:
        return {'ok': True, 'note': 'already patched'}
    if src.count(OLD) != 1:
        return {'ok': False, 'err': 'patch point count %d' % src.count(OLD)}
    new = src.replace(OLD, NEW) + ADD
    try:
        compile(new, P, 'exec')
    except Exception as e:
        return {'ok': False, 'err': 'compile: %s' % e}
    ns = {'__name__': 'chk'}
    checks = {}
    try:
        exec(new, ns)
        ns['_gns'] = lambda s: '새 제품 · 72시간 보증' if s == 'GX' else ''
        ns['_whs'] = lambda s: 72 if s in ('GX', 'GW') else 0
        a = ns['_fmt']('냉장고', 'A', '', '558,140', True, 0, 'GX')
        b = ns['_fmt']('건조기', 'A', '', '500,000', True, 0, 'GW')
        c = ns['_fmt']('휴지', 'B', '', '9,000', True, 0, 'GT')
        d = ns['_fmt']('쌀', 'A', '20일', '30,000', False, 0, 'GR')
        checks = {'a': a, 'b': b, 'c': c, 'd': d}
        ok = (a.count('보증') == 1 and a.endswith('새 제품 · 72시간 보증') and b.endswith('72시간 보증')
              and c.endswith('보증없음') and '보증' not in d)
    except Exception as e:
        return {'ok': False, 'err': 'check: %s' % e}
    if not ok:
        return {'ok': False, 'err': 'sample check failed', 'checks': checks}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'checks': checks}
    open('state/shop_a2a_v30_bak_gnotes.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'checks': checks}
