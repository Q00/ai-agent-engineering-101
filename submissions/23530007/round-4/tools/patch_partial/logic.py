def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "miss = [w for w in FOOD if w in text]\n            rest = text"
    new = "miss = [w for w in FOOD if w in text and w in m.group(1)]\n            rest = text"
    if new in s:
        return {'ok': True, 'already': True}
    if old not in s:
        return {'ok': False, 'err': 'pattern not found'}
    s2 = s.replace(old, new, 1)
    compile(s2, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    open('state/a2a_new_v11_bak398c.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(s2)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}