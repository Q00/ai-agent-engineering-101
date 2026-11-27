import os
OLD = "now - _fnum(st.get('t'), 0) < 300 or"
NEW = "now - _fnum(st.get('t'), 0) < _fmin() or"
HELP = '''

def _fmin():
    try:
        import json as _j
        v = float(_j.load(open('ops/params.json', encoding='utf-8')).get('forum_minutes'))
        return int(v * 60) if v >= 1 else 300
    except Exception:
        return 300
'''
def run(args, kit):
    p = 'state/a2a_forum_v8.py'
    s = open(p, encoding='utf-8').read()
    if '_fmin()' in s:
        return {'already': True}
    if OLD not in s:
        return {'error': 'pattern not found'}
    n = s.replace(OLD, NEW, 1) + HELP
    compile(n, p, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False}
    open('state/a2a_forum_v8_bakmin.py', 'w', encoding='utf-8').write(s)
    tmp = p + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(n)
    os.replace(tmp, p)
    return {'ok': True, 'applied': True}