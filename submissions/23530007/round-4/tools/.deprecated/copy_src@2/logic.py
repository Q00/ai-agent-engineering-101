import os, re

def run(args, kit):
    name = re.sub(r'[^a-z0-9_]', '', str(args.get('name') or 'shop_a2a'))
    dest = re.sub(r'[^A-Za-z0-9_.]', '', str(args.get('dest') or 'shop_a2a_v9.py'))
    src = open('tools/%s/logic.py' % name, encoding='utf-8').read()
    if "open('state/" in src and 'WRAPPER' in src:
        return {'ok': False, 'why': 'source is a wrapper', 'len': len(src)}
    if kit.testing:
        return {'ok': True, 'len': len(src), 'dest': dest, 'testing': True}
    p = 'state/' + dest
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(src)
    os.replace(tmp, p)
    return {'ok': True, 'len': len(src), 'dest': p}