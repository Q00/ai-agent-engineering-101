import os

def run(args, kit):
    p = 'state/a2a_match_base.py'
    s = open(p, encoding='utf-8').read()
    old1 = "'휴지': ['휴지', '화장지'],"
    new1 = "'휴지': ['휴지', '화장지', '티슈'],"
    old2 = "LIFE = ['생활', '휴지', '세제',"
    new2 = "LIFE = ['생활', '휴지', '티슈', '세제',"
    if old1 not in s:
        return {'ok': False, 'why': 'already or missing', 'has': '티슈' in s}
    t = s.replace(old1, new1).replace(old2, new2)
    compile(t, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_match_base_bak_tissue.py', 'w', encoding='utf-8').write(s)
    tmp = p + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(t)
    os.replace(tmp, p)
    return {'ok': True, 'applied': True}
