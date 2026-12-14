def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    o1 = "sc = sum(1 for w in ws if w in hay or (len(w) >= 3 and w[:2] in hay))"
    n1 = "sc = sum(1 for w in ws if w in hay)"
    o2 = "cands.sort(key=lambda x: x[0]); u = cands[0][1]"
    n2 = "cands.sort(key=lambda x: (x[0], float(x[1].get('list_price') or 0))); u = cands[0][1]"
    if o1 not in s or o2 not in s:
        return {'ok': False, 'why': 'pattern missing or already applied'}
    t = s.replace(o1, n1).replace(o2, n2)
    compile(t, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'applied': False}
    open('state/a2a_new_v11_bak_590c.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(t)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}