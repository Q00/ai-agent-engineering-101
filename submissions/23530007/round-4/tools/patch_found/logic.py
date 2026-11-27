import os

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "found = [m.group(1) for m in MSL.finditer(rep) if m.group(1) in text]"
    new = "found = [m.group(1) for m in MSL.finditer(rep) if m.group(1) in text and not any(m.group(1) in str(u.get('name') or '') for u in units)]"
    if old not in s:
        return {'ok': False, 'why': 'pattern missing or already patched', 'patched': new in s}
    t = s.replace(old, new)
    compile(t, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak400.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(t)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}
