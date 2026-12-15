import os
def run(args, kit):
    src = open('state/a2a_new_v11_bak_samecat.py', encoding='utf-8').read()
    compile(src, 'bak', 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'len': len(src), 'applied': False}
    tmp = 'state/a2a_new_v11.py.tmp'
    open(tmp, 'w', encoding='utf-8').write(src)
    os.replace(tmp, 'state/a2a_new_v11.py')
    return {'ok': True, 'len': len(src), 'applied': True}