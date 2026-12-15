import re, os

PFR_LINE = "PFR = re.compile(r'(거절\\s*됐|거절\\s*돼|거절\\s*당|거절\\s*되었|결제가\\s*안\\s*됐|결제가\\s*안\\s*된|결제가\\s*안\\s*돼|결제\\s*안\\s*됐|맞지\\s*않|일치하지\\s*않|서명이\\s*아니|확인되지\\s*않|검증\\s*실패|검증이\\s*실패|결제\\s*실패|결제가\\s*실패|다시\\s*발급|다시\\s*보내)')\n"

def run(args, kit):
    p = 'state/shop_a2a_v50.py'
    src = open(p, encoding='utf-8').read()
    if 'PFR = re.compile' in src:
        return {'ok': True, 'note': 'already patched'}
    old_ret = "return bool(PF.search(t)) and not HSH.search(t)"
    if old_ret not in src:
        return {'ok': False, 'err': 'is_pf line not found'}
    new = src.replace(old_ret, "return bool(PFR.search(t)) and not HSH.search(t)", 1)
    lines = new.split('\n')
    out = []
    n_sorry = 0
    for l in lines:
        if l.startswith('SORRY = '):
            l = "SORRY = '불편을 드려 죄송합니다. 새 결제서를 드릴게요.'"
            n_sorry += 1
        out.append(l)
        if l.startswith('PF = re.compile('):
            out.append(PFR_LINE.rstrip('\n'))
    new = '\n'.join(out)
    if n_sorry != 1:
        return {'ok': False, 'err': 'SORRY line count %d' % n_sorry}
    compile(new, p, 'exec')
    head = new.split('def last_sku')[0]
    ns = {}
    exec(head, ns)
    a = ns['is_pf']('계란 있어요? 서명된 결제서 부탁드려요')
    b = ns['is_pf']('아까 주신 계란 결제서가 가게 지갑 서명과 맞지 않아 결제가 거절됐어요. 다시 보내 주세요')
    if a or not b:
        return {'ok': False, 'err': 'sample check', 'a': a, 'b': b}
    if args.get('apply') and not kit.testing:
        open('state/shop_a2a_v50_bak_529.py', 'w', encoding='utf-8').write(src)
        tmp = p + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(new)
        os.replace(tmp, p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}