def run(args, kit):
    p = 'state/a2a_price_base.py'
    s = open(p, encoding='utf-8').read()
    a = "    _fs = _g(P, ['price', 'floor_margin_sku'], {})\n"
    if s.count(a) != 1:
        return {'error': 'anchor', 'n': s.count(a)}
    nb = ("    try:\n"
          "        _fs = P['price']['floor_margin_sku']\n"
          "    except Exception:\n"
          "        _fs = {}\n")
    n = s.replace(a, nb)
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_price_base_bak_fsku2.py', 'w', encoding='utf-8').write(s)
        open(p, 'w', encoding='utf-8').write(n)
        return {'applied': True}
    return {'ok': True, 'applied': False}