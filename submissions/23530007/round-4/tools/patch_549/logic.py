import os

OLD = "            p = max(int(round(c * sr / 10.0)) * 10, 100)\n"
NEW = OLD + ("            try:\n"
"                _ap = float(_pg(P, ['clear', 'c_out', 'abs_price'], 0) or 0)\n"
"                if _ap >= 1 and _pg(P, ['clear', 'c_out', 'on'], False):\n"
"                    p = int(_ap)\n"
"            except Exception:\n"
"                pass\n")
F = 'state/a2a_price_v19.py'


def run(args, kit):
    src = open(F, encoding='utf-8').read()
    if 'abs_price' in src:
        return {'status': 'already'}
    if src.count(OLD) != 1:
        return {'status': 'target_not_found', 'n': src.count(OLD)}
    new = src.replace(OLD, NEW)
    compile(new, F, 'exec')
    if not args.get('apply') or getattr(kit, 'testing', False):
        return {'status': 'dry_ok'}
    open('state/a2a_price_v19_bak_549.py', 'w', encoding='utf-8').write(src)
    tmp = F + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new)
    os.replace(tmp, F)
    return {'status': 'applied'}