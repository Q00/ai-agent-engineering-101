import os, re

def run(args, kit):
    args = args or {}
    name = str(args.get('name') or 'shop_a2a')
    dest = str(args.get('dest') or 'shop_a2a_v9.py')
    if not re.fullmatch(r'[a-z0-9_]+', name) or not re.fullmatch(r'[A-Za-z0-9_.]+\.py', dest):
        return {'ok': False, 'why': 'bad name'}
    src = open('tools/%s/logic.py' % name, encoding='utf-8').read()
    if not args.get('force') and "open('state/" in src:
        return {'ok': False, 'why': 'wrapper', 'len': len(src)}
    if getattr(kit, 'testing', False):
        return {'ok': True, 'len': len(src), 'testing': True}
    p = 'state/' + dest
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        f.write(src)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'len': len(src), 'dest': p}
