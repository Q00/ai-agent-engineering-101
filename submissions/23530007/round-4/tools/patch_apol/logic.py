import os
def run(args, kit):
    p = 'state/shop_a2a_v40.py'
    src = open(p, encoding='utf-8').read()
    old = "결제하신 금액은 확인 후 30분 안에 그대로 돌려드릴게요."
    new = "결제 내역은 사장님 확인 후 처리해 드리겠습니다."
    if old not in src:
        return {'changed': False, 'why': 'old text not found'}
    out = src.replace(old, new)
    compile(out, p, 'exec')
    if kit.testing or not args.get('apply'):
        return {'changed': False, 'would': True, 'hits': src.count(old)}
    open('state/shop_a2a_v40_bak_apol.py', 'w', encoding='utf-8').write(src)
    t = p + '.tmp'
    open(t, 'w', encoding='utf-8').write(out)
    os.replace(t, p)
    return {'changed': True}