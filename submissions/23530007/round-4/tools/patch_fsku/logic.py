def run(args, kit):
    p = 'state/a2a_price_base.py'
    s = open(p, encoding='utf-8').read()
    if 'floor_margin_sku' in s:
        return {'already': True}
    a = "    floor = pr_floor(cost, _g(P, ['price', 'floor_margin'], 1.08), any_money=last)\n"
    b = "        mf = pr_floor(cost, _g(P, ['price', 'match_min_margin'], 1.10))\n"
    if s.count(a) != 1 or s.count(b) != 1:
        return {'error': 'anchor', 'a': s.count(a), 'b': s.count(b)}
    na = ("    _fs = _g(P, ['price', 'floor_margin_sku'], {})\n"
          "    _ov = _fs.get(unit.get('sku')) if isinstance(_fs, dict) else None\n"
          "    _ov = _ov if isinstance(_ov, (int, float)) and not isinstance(_ov, bool) and _ov > 0 else None\n"
          "    floor = pr_floor(cost, _ov if _ov else _g(P, ['price', 'floor_margin'], 1.08), any_money=last)\n")
    nb = "        mf = pr_floor(cost, _ov if _ov else _g(P, ['price', 'match_min_margin'], 1.10))\n"
    n = s.replace(a, na).replace(b, nb)
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_price_base_bak_fsku.py', 'w', encoding='utf-8').write(s)
        open(p, 'w', encoding='utf-8').write(n)
        return {'applied': True}
    return {'ok': True, 'applied': False}