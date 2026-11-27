import re, os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "if any(w in tk and tk != w and tk in n for tk in re.findall(r'[가-힣]+', text)): continue"
    new = "if any(w in tk and tk != w and (tk in n or re.sub(r'(은|는|이|가|을|를|도|만|이나|나|랑|과|와)$', '', tk) in n) for tk in re.findall(r'[가-힣]+', text)): continue"
    if old not in s:
        return {'ok': False, 'why': 'pattern missing or already patched'}
    t = s.replace(old, new)
    compile(t, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_veg.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(t)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}