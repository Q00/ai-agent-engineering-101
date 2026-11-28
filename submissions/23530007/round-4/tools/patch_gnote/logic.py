import os
P = 'state/shop_a2a_v9.py'

def run(args, kit):
    src = open(P, encoding='utf-8').read()
    lines = src.split('\n')
    hit = [i for i, l in enumerate(lines) if '식품 등급은 인증서의 남은 기한 기준' in l]
    if not hit:
        return {'ok': True, 'changed': 0, 'note': 'tail not found (already patched?)'}
    for i in hit:
        ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        lines[i] = ind + 'pass  # mbcd2a7: grade note tail removed'
    new = '\n'.join(lines)
    compile(new, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'changed': len(hit), 'lines': hit, 'applied': False}
    with open('state/shop_a2a_v9_bak_gnote.py', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = P + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, P)
    return {'ok': True, 'changed': len(hit), 'lines': hit, 'applied': True}
