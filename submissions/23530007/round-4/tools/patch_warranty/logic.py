import os, json
B = 'state/a2a_new_base.py'
V = 'state/a2a_new_v7.py'
WH = '''

def _wh(u):
    try:
        import json as _j
        w = (_j.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku') or {}).get(str((u or {}).get('sku')))
        return max(0, int(w))
    except Exception:
        return 0


'''
OLD_L = "q['grade'], _left(q), format(p"
NEW_L = "q['grade'], (('%d시간 보증' % _wh(u)) if q.get('goods') and _wh(u) else _left(q)), format(p"
OLD_W = "'warranty_hours': 0}"
NEW_W = "'warranty_hours': _wh(u)}"


def _wr(p, s):
    t = p + '.tmp'
    with open(t, 'w', encoding='utf-8') as f:
        f.write(s)
    os.replace(t, p)


def run(args, kit):
    b = open(B, encoding='utf-8').read()
    v = open(V, encoding='utf-8').read()
    if 'def _wh(' in b:
        return {'ok': True, 'note': 'already patched'}
    if b.count(OLD_L) != 1 or b.count(OLD_W) != 1 or v.count(OLD_W) != 1 or b.count('\ndef _line(') != 1:
        return {'ok': False, 'err': 'patch points', 'bL': b.count(OLD_L), 'bW': b.count(OLD_W), 'vW': v.count(OLD_W)}
    nb = b.replace('\ndef _line(', WH.rstrip('\n') + '\n\n\ndef _line(', 1).replace(OLD_L, NEW_L, 1).replace(OLD_W, NEW_W, 1)
    nv = v.replace(OLD_W, NEW_W, 1)
    compile(nb, B, 'exec'); compile(nv, V, 'exec')
    ns = {}
    exec(nb, ns)
    fr = {'sku': 'G4e4eabdb', 'name': '삼성 냉장고', 'list_price': 400000}
    ot = {'sku': 'Gxxxx', 'name': '기타', 'list_price': 10000}
    w1, w0 = ns['_wh'](fr), ns['_wh'](ot)
    l1 = ns['_line'](fr, {'goods': True, 'grade': 'A', 'left_h': None}, 380000)
    l0 = ns['_line'](ot, {'goods': True, 'grade': 'A', 'left_h': None}, 9000)
    lf = ns['_line'](ot, {'goods': False, 'grade': 'A', 'left_h': 100}, 9000)
    ok = w0 == 0 and '보증은 없습니다' in l0 and '기한' in lf and (w1 == 0 or '%d시간 보증' % w1 in l1)
    out = {'ok': ok, 'wh_fridge': w1, 'wh_other': w0, 'line': l1[:160], 'v11_def_line': open('state/a2a_new_v11.py', encoding='utf-8').read().count('def _line(')}
    if ok and args.get('apply') and not getattr(kit, 'testing', False):
        _wr(B.replace('.py', '_bakwh.py'), b); _wr(V.replace('.py', '_bakwh.py'), v)
        _wr(B, nb); _wr(V, nv)
        out['applied'] = True
    return out
