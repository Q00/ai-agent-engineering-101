import os

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    n = s.replace('SIM = re.compile', 'SIMRE = re.compile').replace('SIM.search(', 'SIMRE.search(')
    ok = ('SIMRE = re.compile' in n) and ('SIMRE.search(' in n)
    compile(n, 'x', 'exec')
    if args.get('apply') and ok and not kit.testing and n != s:
        open('state/a2a_new_v11_bak387.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'applied': False, 'ok': ok, 'changed': n != s}
