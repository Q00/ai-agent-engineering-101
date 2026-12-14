import os, shutil
P = 'state/restock_base.py'
OLD1 = "scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C')"
NEW1 = "scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000)"
OLD2 = "nunits = len([u for u in us if u.get('grade') != 'C'])"
NEW2 = "nunits = len([u for u in us if u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000])"
def run(args, kit):
    if kit.testing or not args.get('apply'):
        return {'applied': False, 'note': 'testing or apply false'}
    s = open(P, encoding='utf-8').read()
    if OLD1 not in s or OLD2 not in s:
        return {'applied': False, 'error': 'pattern missing', 'has1': OLD1 in s, 'has2': OLD2 in s}
    n = s.replace(OLD1, NEW1).replace(OLD2, NEW2)
    compile(n, P, 'exec')
    shutil.copy(P, 'state/restock_base_bak431.py')
    open(P + '.tmp', 'w', encoding='utf-8').write(n)
    os.replace(P + '.tmp', P)
    return {'applied': True}