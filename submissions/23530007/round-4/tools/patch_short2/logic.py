import os, py_compile
F = 'state/shop_a2a_v30.py'
BAK = 'state/shop_a2a_v30_bak_short.py'
NEW = '결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'

def patch(src):
    lines = src.split('\n')
    n = 0
    for i, l in enumerate(lines):
        if l.startswith('END = ') or l.startswith('END2 = '):
            lines[i] = l.split('=')[0] + "= '" + NEW + "'"
            n += 1
    return '\n'.join(lines), n

def run(args, kit):
    if args.get('revert'):
        if args.get('apply') and not kit.testing and os.path.exists(BAK):
            open(F, 'w', encoding='utf-8').write(open(BAK, encoding='utf-8').read())
        return 'revert'
    src = open(F, encoding='utf-8').read()
    new, n = patch(src)
    open(F + '.tmp.py', 'w', encoding='utf-8').write(new)
    try:
        py_compile.compile(F + '.tmp.py', doraise=True)
    except Exception as e:
        os.remove(F + '.tmp.py')
        return 'compile fail %s' % e
    os.remove(F + '.tmp.py')
    if args.get('apply') and not kit.testing and n == 2:
        if not os.path.exists(BAK):
            open(BAK, 'w', encoding='utf-8').write(src)
        open(F + '.new', 'w', encoding='utf-8').write(new)
        os.replace(F + '.new', F)
    return {'repl': n}