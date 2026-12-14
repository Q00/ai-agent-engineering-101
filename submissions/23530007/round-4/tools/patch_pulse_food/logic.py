import os, shutil
P = 'state/pulse_base.py'
COND = "u.get('grade') != 'C' and u.get('kind') != 'goods' and int(u.get('list_price') or 0) < 30000"
def run(args, kit):
    if kit.testing or not args.get('apply'):
        return {'applied': False, 'note': 'testing or apply false'}
    s = open(P, encoding='utf-8').read()
    o = "u.get('grade') != 'C'"
    if s.count(o) < 3:
        return {'applied': False, 'error': 'pattern missing', 'n': s.count(o)}
    n = s.replace(o, COND)
    compile(n, P, 'exec')
    shutil.copy(P, 'state/pulse_base_bak431.py')
    open(P + '.tmp', 'w', encoding='utf-8').write(n)
    os.replace(P + '.tmp', P)
    return {'applied': True, 'replaced': s.count(o)}