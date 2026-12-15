import os, re, json
HELPER = '''
_CATC = {}
def _samecat(units, keys, kit):
    import httpx
    try:
        if not _CATC.get('rows'):
            _CATC['rows'] = httpx.get(kit.market + '/api/catalog', timeout=3).json()
        cats = set()
        for k in keys:
            if k and len(k) >= 2:
                for c in _CATC['rows']:
                    if k in str(c.get('name')):
                        cats.add(str(c.get('category')))
        return [u for u in units if str(u.get('grade')).upper() in ('A', 'B') and str(u.get('category')) in cats]
    except Exception:
        return []
'''
P = 'state/a2a_new_v11.py'
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    lines = src.split('\n')
    idx = [i for i, l in enumerate(lines) if l.startswith("            alt = [u for u in units if str(u.get('grade')).upper() in ('A', 'B') and any(k and")]
    if len(idx) != 1:
        return {'ok': False, 'why': 'line not found', 'n': len(idx)}
    lines[idx[0]] = "            alt = _samecat(units, keys, kit)"
    new = '\n'.join(lines) + HELPER
    compile(new, P, 'exec')
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'applied': False, 'line': idx[0] + 1}
    open('state/a2a_new_v11_bak_samecat.py', 'w', encoding='utf-8').write(src)
    open(P + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(P + '.tmp', P)
    return {'ok': True, 'applied': True, 'line': idx[0] + 1}
