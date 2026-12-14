import os
P = 'state/a2a_new_v11.py'
OLD = "        if rep.startswith('죄송합니다, 찾으시는'):"
NEW = "        if rep.startswith(('죄송합니다, 찾으시는', '죄송해요, 찾으시는')):"
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if src.count(OLD) != 1:
        return {'ok': False, 'why': 'line not found', 'n': src.count(OLD)}
    new = src.replace(OLD, NEW)
    compile(new, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/a2a_new_v11_bak_sorry.py', 'w', encoding='utf-8').write(src)
    open(P + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(P + '.tmp', P)
    return {'ok': True, 'applied': True}
