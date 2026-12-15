import os
OLD = "s2 = ('비슷한 것으로는 ' + ', '.join(sims) + '이 있습니다. 원하시면 이름을 말씀해 주세요.') if sims else '원하시는 다른 품목을 말씀해 주세요.'"
NEW = "s2 = '원하시는 다른 품목을 말씀해 주세요.'"
P = 'state/a2a_new_v11.py'

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if NEW in src and OLD not in src:
        return {'ok': True, 'already': True}
    if src.count(OLD) != 1:
        return {'ok': False, 'err': 'patch point count %d' % src.count(OLD)}
    out = src.replace(OLD, NEW)
    compile(out, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True, 'len': len(out)}
    with open('state/a2a_new_v11_bak_sims.py', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = P + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(out)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'len': len(out)}
