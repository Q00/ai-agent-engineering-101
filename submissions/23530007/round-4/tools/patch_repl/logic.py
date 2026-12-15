import os, re
OLD = '(나서|났는데|났어서)'
NEW = '(나서|났는데|났어서|났어요|났어|났습니다|났고|났네요|났음|났거든요)'
P = 'state/a2a_new_base.py'
SAMPLES = [
 ('냉장고가 고장 났어요. 새 냉장고 있나요? 배송이랑 설치도 되나요?', False),
 ('세탁기가 고장 나서 새로 사려고요', False),
 ('여기서 산 냉장고가 고장 났어요', True),
 ('냉장고 고장 났어요 환불해 주세요', True),
 ('냉장고가 고장 났어요', True),
 ('돈은 보냈는데 물건을 못 받았어요', True),
 ('쌀 있나요?', False)]

def _check(src):
    lines = src.split('\n')
    head = '\n'.join(lines[:28])
    ns = {'re': re}
    exec(head, ns)
    bad = []
    for t, want in SAMPLES:
        got = bool(ns['is_complaint'](t))
        if got != want:
            bad.append([t, got])
    return bad

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if NEW in src:
        return {'ok': True, 'msg': 'already patched', 'check': _check(src)}
    line = [l for l in src.split('\n') if l.startswith('REPL = ')]
    if not line or OLD not in line[0]:
        return {'ok': False, 'error': 'patch point missing'}
    new_line = line[0].replace(OLD, NEW, 1)
    new = src.replace(line[0], new_line, 1)
    compile(new, P, 'exec')
    before = _check(src)
    bad = _check(new)
    if bad:
        return {'ok': False, 'error': 'samples failed', 'bad': bad}
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False, 'before_bad': before}
    open('state/a2a_new_base_bak_repl.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'before_bad': before}
