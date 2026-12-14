import os
def run(args, kit):
    src = open('state/shop_a2a_v50_bak_576.py', encoding='utf-8').read()
    compile(src, 'bak576', 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(src)}
    tmp = 'state/shop_a2a_v50.py.tmp'
    open(tmp, 'w', encoding='utf-8').write(src)
    os.replace(tmp, 'state/shop_a2a_v50.py')
    return {'ok': True, 'applied': True, 'len': len(src)}