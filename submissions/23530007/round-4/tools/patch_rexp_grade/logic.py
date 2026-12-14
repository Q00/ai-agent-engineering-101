def run(args, kit):
    import os
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    if 'GRW' in s:
        return {'ok': 'already'}
    old = "if str(u.get('sku')) == str(sku) and isinstance"
    if old not in s:
        return {'error': 'anchor missing'}
    new = "if str(u.get('sku')) == str(sku) and (not GRW(whole) or str(u.get('grade')) == GRW(whole)) and isinstance"
    t = s.replace(old, new, 1)
    t += "\n\ndef GRW(w):\n    m = re.search(r'([ABC])등급', str(w or ''))\n    return m.group(1) if m else ''\n"
    compile(t, p, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/shop_a2a_v30_bak_rexp_gr.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(t)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
