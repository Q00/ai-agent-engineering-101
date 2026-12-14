import os

def run(args, kit):
    src = 'state/shop_a2a_v50_bak_573.py'
    dst = 'state/shop_a2a_v50.py'
    t = open(src, encoding='utf-8').read()
    compile(t, src, 'exec')
    if kit.testing or not (args or {}).get('apply'):
        return {'ok': True, 'len': len(t), 'applied': False}
    open(dst + '.tmp', 'w', encoding='utf-8').write(t)
    os.replace(dst + '.tmp', dst)
    return {'ok': True, 'len': len(t), 'applied': True}
