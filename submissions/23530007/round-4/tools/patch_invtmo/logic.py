import os

P = 'state/a2a_state_base.py'
OLD = "r = httpx.get(kit.market + '/api/inventory', headers=st_auth(kit), timeout=6)"
NEW = "r = httpx.get(kit.market + '/api/inventory', headers=st_auth(kit), timeout=2)"


def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if NEW in src and OLD not in src:
        return {'ok': True, 'already': True}
    if src.count(OLD) != 1:
        return {'ok': False, 'err': 'pattern count %d' % src.count(OLD)}
    new = src.replace(OLD, NEW)
    compile(new, P, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'len': len(new)}
    with open('state/a2a_state_base_bak421.py', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = P + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'len': len(new)}
