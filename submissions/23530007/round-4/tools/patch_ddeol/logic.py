import re
WRAP = '''
_compact0 = compact
def compact(r):
    try:
        txt = r.get('reply') if isinstance(r, dict) else None
        dl = ''
        if isinstance(txt, str):
            for l in txt.split('\\n'):
                if l.strip().startswith('(떨이)'):
                    dl = l.strip()[:90]
    except Exception:
        dl = ''
    r = _compact0(r)
    try:
        if dl and isinstance(r, dict) and isinstance(r.get('reply'), str) and '(떨이)' not in r['reply']:
            ls = r['reply'].split('\\n')
            ls = ls[:-1] + [dl] + ls[-1:] if len(ls) > 1 else ls + [dl]
            while len('\\n'.join(ls)) > 250:
                k = [i for i, l in enumerate(ls) if not re.match(r'\\d\\)', l) and l != dl and i < len(ls) - 1]
                if not k: break
                ls.pop(k[0])
            o = '\\n'.join(ls)
            r['reply'] = o[:250]
    except Exception:
        pass
    return r
'''
def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    src = open(p, encoding='utf-8').read()
    if '_compact0' in src:
        return {'ok': True, 'note': 'already'}
    new = src.rstrip('\n') + '\n' + WRAP
    compile(new, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True, 'len': len(new)}
    open('state/shop_a2a_v30_bak_ddeol.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    import os
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}