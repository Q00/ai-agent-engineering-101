def run(args, kit):
    import os
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    old = "_FLOW_PRE_590(dict(a, text=str(u.get('sku')), _units=[u]), kit, ns)"
    new = "_FLOW_PRE_590(dict(a, text='떨이 ' + str(u.get('sku')), _units=[u]), kit, ns)"
    if old not in src: return {'missing': True}
    if new in src: return {'already': True}
    out = src.replace(old, new)
    compile(out, p, 'exec')
    if not args.get('apply') or kit.testing: return {'compiled': True, 'applied': False}
    open('state/a2a_new_v11_bak_590b.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(out)
    os.replace(p + '.tmp', p)
    return {'applied': True}