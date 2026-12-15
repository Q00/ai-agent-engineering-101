import os, re
def run(args, kit):
    p = 'state/a2a_new_base.py'
    s = open(p, encoding='utf-8').read()
    old = "            if w not in txt:\n                miss.append(w)"
    if old not in s:
        return {'ok': False, 'why': 'pattern not found'}
    new = "            if not any(t == w or t.endswith(w) for t in re.split(r'\\s+', txt)):\n                miss.append(w)"
    s2 = s.replace(old, new)
    compile(s2, p, 'exec')
    # sample check of the token rule
    toks = '칫솔꽂이 쌀 현미쌀'.split()
    ok = (not any(t == '칫솔' or t.endswith('칫솔') for t in toks)) and any(t.endswith('쌀') for t in toks)
    if not ok:
        return {'ok': False, 'why': 'sample'}
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_base_bak_nc4.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(s2)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}