import os
P = 'state/a2a_new_v11.py'
A = "            if isinstance(r2, dict) and r2.get('data'):\n                d = r2['data']\n"
NEW = "            if isinstance(r2, dict) and r2.get('data') and wd and wd in str(alt[0].get('name') or ''):\n                return r2\n"

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if NEW in src:
        return {'ok': True, 'already': True}
    n = src.count(A)
    if n != 1:
        return {'ok': False, 'error': 'anchor count %d' % n}
    out = src.replace(A, NEW + A)
    compile(out, P, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(out)}
    open('state/a2a_new_v11_bak_namehit.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(out)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'len': len(out)}
