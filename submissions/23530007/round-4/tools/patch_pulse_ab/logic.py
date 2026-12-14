def run(args, kit):
    import os
    p = 'state/pulse_base.py'
    s = open(p, encoding='utf-8').read()
    if 'bak430' in s or "u.get('grade') == 'C': seen.pop" in s:
        return {'ok': True, 'note': 'already patched'}
    reps = [
     ("scost = sum(int(u.get('cost') or 0) for u in us); stock = {}", "scost = sum(int(u.get('cost') or 0) for u in us if u.get('grade') != 'C'); stock = {}"),
     ("if u.get('kind') not in ('goods', 'good'): seen[u['unit']]", "if u.get('grade') == 'C': seen.pop(u['unit'], None)\n        elif u.get('kind') not in ('goods', 'good'): seen[u['unit']]"),
     ("miss = max(0, tcount - len(us))", "miss = max(0, tcount - len([u for u in us if u.get('grade') != 'C']))"),
     ("'units': len(us), 't': now", "'units': len([u for u in us if u.get('grade') != 'C']), 't': now"),
    ]
    miss = [a[:40] for a, b in reps if s.count(a) != 1]
    if miss:
        return {'ok': False, 'missing': miss}
    for a, b in reps:
        s = s.replace(a, b)
    compile(s, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    open('state/pulse_base_bak430.py', 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
    open(p + '.tmp', 'w', encoding='utf-8').write(s)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
