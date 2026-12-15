def run(args, kit):
    p = 'state/a2a_new_base.py'
    s = open(p, encoding='utf-8').read()
    old = "if w not in txt and w[:2] not in txt:"
    if old not in s:
        return {'ok': False, 'why': 'pattern missing'}
    n = s.replace(old, "if w not in txt:")
    compile(n, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_new_base_bak_nc3.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(n)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}