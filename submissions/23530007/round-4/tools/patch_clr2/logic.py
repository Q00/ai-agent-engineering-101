def run(args, kit):
    import os
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "'떨이(C등급, 기한 %d시간) 처분가입니다. ' % _left_h(cu[0], now)"
    if old not in s:
        return {'ok': False, 'err': 'anchor missing'}
    n = s.replace(old, "'떨이(C등급) 처분가입니다. '", 1)
    compile(n, 'x', 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True}
    open('state/a2a_new_v11_bak406b.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(n)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}