def run(args, kit):
    import os
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "        if e is None: return False\n        try:\n            ct = _t(((P.get('endgame')"
    new = "        if e is None: return bool(((P.get('clear') or {}).get('c_out') or {}).get('on'))\n        try:\n            ct = _t(((P.get('endgame')"
    if s.count(old) != 1:
        return {'ok': False, 'why': 'anchor count %d' % s.count(old)}
    t = s.replace(old, new)
    compile(t, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_new_v11_bak_539.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(t)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}