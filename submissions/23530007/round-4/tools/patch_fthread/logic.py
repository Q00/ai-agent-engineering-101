import os
PTH = 'state/a2a_forum_v8.py'
OLD = "    if len(rt) < 2 and n % 3 == 2:\n"
NEW = "    if len(rt) < 2 and n % 3 == 2 and bool(((P.get('forum_thread_reply') if isinstance(P, dict) else None) or {}).get('on', False)):\n"
def run(args, kit):
    src = open(PTH, encoding='utf-8').read()
    if NEW in src:
        return {'ok': True, 'already': True}
    if src.count(OLD) != 1:
        return {'ok': False, 'error': 'patch point count %d' % src.count(OLD)}
    out = src.replace(OLD, NEW)
    compile(out, PTH, 'exec')
    chk = []
    for on in (False, True):
        P = {'forum_thread_reply': {'on': on}}
        chk.append(bool(((P.get('forum_thread_reply') if isinstance(P, dict) else None) or {}).get('on', False)))
    if chk != [False, True]:
        return {'ok': False, 'chk': chk}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'chk': chk}
    open('state/a2a_forum_v8_bak_fthread.py', 'w', encoding='utf-8').write(src)
    tmp = PTH + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(out)
    os.replace(tmp, PTH)
    return {'ok': True, 'applied': True, 'len': len(out)}
