import os
def run(args, kit):
    path = 'state/a2a_price_v14.py'
    src = open(path, encoding='utf-8').read()
    if 'c_any_ratio_sku' in src:
        return {'already': True}
    old = "        r = float(_g(P, ['clear', 'c_any_ratio'], 0.6) or 0.6)\n"
    if old not in src:
        return {'error': 'line not found'}
    new = old + ("        try:\n"
                 "            _rs = (P.get('clear') or {}).get('c_any_ratio_sku') or {}\n"
                 "            if isinstance(_rs, dict) and unit.get('sku') in _rs:\n"
                 "                r = float(_rs[unit.get('sku')])\n"
                 "        except Exception:\n"
                 "            pass\n")
    out = src.replace(old, new, 1)
    compile(out, 'a2a_price_v14', 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/a2a_price_v14_bak_480.py', 'w', encoding='utf-8').write(src)
    open(path + '.tmp', 'w', encoding='utf-8').write(out)
    os.replace(path + '.tmp', path)
    return {'ok': True, 'applied': True}