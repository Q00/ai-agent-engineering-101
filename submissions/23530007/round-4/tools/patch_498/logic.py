def run(args, kit):
    p = 'state/a2a_new_base.py'
    s = open(p, encoding='utf-8').read()
    a = "        for w in re.findall(r'[가-힣]{2,}', text):\n            for suf in"
    b = "        for w in re.findall(r'[가-힣]{2,}', text):\n            if any(t == w or t.endswith(w) for t in re.split(r'\\s+', txt)):\n                continue\n            for suf in"
    c1 = "죄송해요, %s는 이 시장"
    c2 = "죄송해요, 찾으시는 물건은 이 시장"
    d1 = "거예요.' % _w,"
    d2 = "거예요.',"
    if a not in s or c1 not in s or d1 not in s:
        return {'err': 'pattern', 'a': a in s, 'c': c1 in s, 'd': d1 in s}
    n = s.replace(a, b, 1).replace(c1, c2, 1).replace(d1, d2, 1)
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_base_bak_498.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n)
        import os
        os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'applied': False, 'ok': True}