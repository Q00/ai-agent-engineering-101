def run(args, kit):
    import os
    p = 'state/restock_base.py'
    s = open(p, encoding='utf-8').read()
    a = "have = {}; scost = sum(int(u.get('cost') or 0) for u in us)"
    b = "have = {}; scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C')"
    c = "nunits = len(us)"
    d = "nunits = len([u for u in us if u.get('grade') != 'C'])"
    if b in s:
        return {'ok': True, 'note': 'already patched'}
    if s.count(a) != 1 or s.count(c) != 1:
        return {'ok': False, 'err': 'anchor', 'a': s.count(a), 'c': s.count(c)}
    s = s.replace(a, b).replace(c, d)
    compile(s, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    open('state/restock_base_bak430.py', 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
    open(p + '.tmp', 'w', encoding='utf-8').write(s)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}