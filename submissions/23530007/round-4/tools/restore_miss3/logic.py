import os
def run(args, kit):
    src = 'state/a2a_new_v11_bak_miss3.py'
    dst = 'state/a2a_new_v11.py'
    if not os.path.exists(src):
        return {'ok': False, 'err': 'no backup'}
    t = open(src, encoding='utf-8').read()
    compile(t, src, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(t)}
    tmp = dst + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(t)
    os.replace(tmp, dst)
    return {'ok': True, 'applied': True, 'len': len(t)}