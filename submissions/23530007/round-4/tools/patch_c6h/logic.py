import os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    a1 = "if str(u.get('grade')).upper() == 'C' and _hit(u, text)]"
    b1 = "if str(u.get('grade')).upper() == 'C' and _hit(u, text) and _left_h(u, now) >= 6]"
    a2 = "if cheap: units = units + sc"
    b2 = "if cheap:\n            sc = [u for u in sc if _left_h(u, now) >= 6]\n            cheap = bool(sc)\n        if cheap: units = units + sc"
    if a1 not in s or a2 not in s:
        return {'ok': False, 'why': 'anchor missing', 'done': b1 in s}
    n = s.replace(a1, b1, 1).replace(a2, b2, 1)
    compile(n, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_new_v11_bak_c6h.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(n)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}