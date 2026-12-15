import re

OLD = "        if isinstance(e, str) and not re.fullmatch"
NEW = ("        if e is None:\n"
       "            try:\n"
       "                _iv = json.load(open('state/a2a_inv.json', encoding='utf-8')).get('inv', {})\n"
       "                for _u in _iv.get('units', []):\n"
       "                    if _u.get('unit') == o.get('unit'):\n"
       "                        e = _u.get('expires_at')\n"
       "                        break\n"
       "            except Exception:\n"
       "                pass\n")

def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    try:
        s = open(p, encoding='utf-8').read()
    except Exception as ex:
        return {'ok': False, 'err': str(ex)}
    if 'a2a_inv.json' in s.split('def _lexp')[0]:
        return {'ok': True, 'note': 'already patched'}
    if s.count(OLD) != 1:
        return {'ok': False, 'err': 'anchor count %d' % s.count(OLD)}
    n = s.replace(OLD, NEW + OLD)
    try:
        compile(n, p, 'exec')
    except Exception as ex:
        return {'ok': False, 'err': 'compile ' + str(ex)}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'compiles': True}
    open('state/shop_a2a_v30_bak_expunit.py', 'w', encoding='utf-8').write(s)
    t = p + '.tmp'
    open(t, 'w', encoding='utf-8').write(n)
    import os
    os.replace(t, p)
    return {'ok': True, 'applied': True}
