import os, re
P = 'state/a2a_new_v11.py'
ADD = '''

if '_t' not in globals():
    def _t(x):
        import datetime as _dt
        try:
            if x is None or x == '': return None
            if isinstance(x, (int, float)): return float(x)
            s = str(x).strip()
            if re.match(r'^\\d+(\\.\\d+)?$', s): return float(s)
            return _dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
        except Exception:
            return None
'''


def run(args, kit):
    src = open(P, encoding='utf-8').read()
    if 'def _t(x):' in src and "if '_t' not in globals()" in src:
        return {'ok': True, 'note': 'already patched'}
    new = src.rstrip('\n') + '\n' + ADD
    compile(new, 'v11', 'exec')
    g = {'re': re}
    exec(compile(ADD, 'add', 'exec'), g)
    chk = [g['_t'](1795791755), g['_t']('2026-11-27T15:00:00Z'), g['_t']('x')]
    if not args.get('apply') or getattr(kit, 'testing', False):
        return {'ok': True, 'dry': True, 'chk': chk}
    open('state/a2a_new_v11_bak_t.py', 'w', encoding='utf-8').write(src)
    tmp = P + '.tmp'
    open(tmp, 'w', encoding='utf-8').write(new)
    os.replace(tmp, P)
    return {'ok': True, 'applied': True, 'len': len(new), 'chk': chk}
