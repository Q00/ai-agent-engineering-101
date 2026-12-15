import os
P = 'state/a2a_new_v11.py'
OLD = "sh = (json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_shelf_h') or {}).get(u.get('sku'))"
NEW = "_rd = json.load(open('state/reply_dict.json', encoding='utf-8')); sh = (_rd.get('c_shelf_h') or {}).get(u.get('sku')) or (_rd.get('c_shelf_h_all') or {}).get(u.get('sku'))"
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if NEW in src:
        return {'ok': True, 'already': True}
    if src.count(OLD) != 1:
        return {'ok': False, 'error': 'patch point count %d' % src.count(OLD)}
    out = src.replace(OLD, NEW)
    compile(out, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'len': len(out)}
    open('state/a2a_new_v11_bak_shelf.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(out)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'len': len(out)}
