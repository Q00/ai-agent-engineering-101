import os
def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    old = "_fmt(name, g, _lexp(whole), price, goods, cap, sku)))"
    new = "_fmt(name, g, _rexp(cs, i, sku, whole), price, goods, cap, sku)))"
    if '_rexp(' in s:
        return {'ok': True, 'note': 'already'}
    if s.count(old) != 1:
        return {'ok': False, 'err': 'anchor %d' % s.count(old)}
    s2 = s.replace(old, new)
    s2 += "\n\ndef _rexp(cs, i, sku, whole):\n    try:\n        for c in cs:\n            if str(c.get('item') or c.get('sku') or '') == str(sku):\n                e = _exp(c.get('checkout_jwt') or c.get('jwt') or '')\n                if e:\n                    return e\n    except Exception:\n        pass\n    return _lexp(whole)\n"
    compile(s2, p, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True}
    open('state/shop_a2a_v30_bak_rowexp.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(s2)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
