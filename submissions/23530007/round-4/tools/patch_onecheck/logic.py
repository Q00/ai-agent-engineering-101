import re, os, json

CODE = '''

def _oc_on():
    try:
        v = json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}
        return v.get('one_checkout') is True
    except Exception:
        return False

def _oc_apply(args, r, on=None):
    if on is None:
        on = _oc_on()
    if not on or not isinstance(r, dict) or r.get('defer'):
        return r
    d = r.get('data')
    cs = d.get('checkouts') if isinstance(d, dict) else None
    if not isinstance(cs, list):
        return r
    cs = [c for c in cs if isinstance(c, dict)]
    if len(cs) < 2:
        return r
    t = str((args or {}).get('text') or '')
    m = re.search(r'(\\d)\\s*번', t)
    i = int(m.group(1)) - 1 if m else 0
    if i < 0 or i >= len(cs):
        i = 0
    c = cs[i]
    d2 = dict(d)
    d2.update(c)
    d2['checkouts'] = [c]
    ls = [l for l in str(r.get('reply') or '').split(chr(10)) if not re.search(r'주문서 \\d+개를 함께', l)]
    ls.append('%d번 결제서입니다. 다른 번호를 말씀하시면 그 상품 결제서를 드릴게요.' % (i + 1))
    return dict(r, data=d2, reply=chr(10).join(ls))

_RUN_PRE_OC = run
def run(args, kit):
    r = _RUN_PRE_OC(args, kit)
    try:
        r = _oc_apply(args, r)
    except Exception:
        pass
    return r
'''

def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    if isinstance(args, dict) and args.get('_t'):
        ns = {'json': json, 're': re}
        exec("def run(a,k):\n    return k\n" + CODE, ns)
        return {'r': ns['_oc_apply'](args['_t'], args['_r'], args.get('_on'))}
    src = open(p, encoding='utf-8').read()
    if '_RUN_PRE_OC' in src:
        return {'ok': True, 'note': 'already'}
    new = src + CODE
    compile(new, p, 'exec')
    if kit.testing or not (isinstance(args, dict) and args.get('apply')):
        return {'ok': True, 'applied': False}
    open('state/shop_a2a_v30_bak_oc.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}