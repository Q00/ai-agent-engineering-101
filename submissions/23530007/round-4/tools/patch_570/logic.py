import time, os

OLD = "    for hh, r in sorted((float(a), float(b)) for a, b in bc.get('steps', [])):\n"
NEW = ("    st = bc.get('steps', [])\n"
       "    ss = bc.get('sku_steps')\n"
       "    if isinstance(ss, dict) and isinstance(ss.get(unit.get('sku')), list):\n"
       "        st = ss[unit.get('sku')]\n"
       "    for hh, r in sorted((float(a), float(b)) for a, b in st):\n")

def run(args, kit):
    path = 'state/a2a_price_v19.py'
    src = open(path, encoding='utf-8').read()
    if 'sku_steps' in src:
        return {'ok': True, 'note': 'already patched'}
    if src.count(OLD) != 1:
        return {'ok': False, 'err': 'anchor not found', 'n': src.count(OLD)}
    new = src.replace(OLD, NEW)
    compile(new, path, 'exec')
    ns = {'__name__': 'p570'}
    exec(new, ns)
    now = time.time()
    ns['_shelf_h'] = lambda s: 48.0
    P = {'clear': {'before_c': {'first_h': 24, 'steps': [[12, 1.0], [6, 0.8], [3, 0.5]],
                                 'sku_steps': {'GB': [[6, 1.0], [3, 0.8], [1.5, 0.5]]}}}}
    def u(sku, h):
        return {'sku': sku, 'list_price': 5000, 'cost': 2000, 'grade': 'A', 'kind': 'food',
                'expires_at': now + (h + 21.6) * 3600}
    f = ns['_bc_price']
    a = f(u('GB', 8), {'price': 4000}, P, now).get('price')
    b = f(u('GB', 5), {'price': 4000}, P, now).get('price')
    c = f(u('GX', 8), {'price': 4000}, P, now).get('price')
    ok = (a == 4000 and b == 2000 and c == 2000)
    res = {'ok': ok, 'a': a, 'b': b, 'c': c}
    if ok and args.get('apply') and not kit.testing:
        open('state/a2a_price_v19_bak_570.py', 'w', encoding='utf-8').write(src)
        tmp = path + '.tmp'
        open(tmp, 'w', encoding='utf-8').write(new)
        os.replace(tmp, path)
        res['written'] = True
    return res