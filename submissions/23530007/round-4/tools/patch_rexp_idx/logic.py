def run(args, kit):
    import os
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    old = "def _rexp(cs, i, sku, whole):\n    try:\n"
    if 'e0 = _exp(cs[i]' in s:
        return {'ok': 'already'}
    if old not in s:
        return {'error': 'anchor missing'}
    new = old + "        if i < len(cs) and str(cs[i].get('item') or cs[i].get('sku') or '') == str(sku):\n            e0 = _exp(cs[i].get('checkout_jwt') or cs[i].get('jwt') or '')\n            if e0:\n                return e0\n"
    t = s.replace(old, new, 1)
    compile(t, p, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/shop_a2a_v30_bak_rexp_idx.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(t)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
