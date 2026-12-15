import os
P = 'state/a2a_new_base.py'
OLD = "'죄송합니다, 찾으시는 물건은 지금 없습니다. 있는 것: ' + ', '.join(ls)"
NEW = "'죄송해요, 찾으시는 물건은 지금 저희 가게에 없어요. 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.'"
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if OLD not in src:
        return {'ok': False, 'why': 'pattern not found (maybe already patched)', 'patched': NEW in src}
    new = src.replace(OLD, NEW, 1)
    compile(new, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'would_change': 1}
    open('state/a2a_new_base_bak_nolist.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True}