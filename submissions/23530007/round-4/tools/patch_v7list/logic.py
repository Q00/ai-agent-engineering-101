import os
def run(args, kit):
    p = 'state/a2a_new_v7.py'
    src = open(p, encoding='utf-8').read()
    old = "r['reply'] = NO + '. 있는 것: ' + ', '.join(ls)"
    new = "r['reply'] = NO + '. 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.'"
    if old not in src:
        return {'ok': False, 'why': 'line not found'}
    out = src.replace(old, new)
    compile(out, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_new_v7_bak_449.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(out)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}