import re, shutil, os

def run(args, kit):
    p = 'state/shop_a2a_v30.py'
    s = open(p, encoding='utf-8').read()
    if '_cg(' in s:
        return {'ok': True, 'note': 'already'}
    a = "if i < len(cs) and str(cs[i].get('item') or cs[i].get('sku') or '') == str(sku):"
    b = "            if str(c.get('item') or c.get('sku') or '') == str(sku):"
    if a not in s or b not in s:
        return {'ok': False, 'err': 'anchor'}
    s = s.replace(a, a[:-1] + " and _cgok(cs[i], whole):")
    s = s.replace(b, b[:-1] + " and _cgok(c, whole):")
    s += """

def _cg(c):
    try:
        g = c.get('grade') or ''
        if not g:
            j = c.get('checkout_jwt') or c.get('jwt') or ''
            q = j.split('.')[1]
            q += '=' * (-len(q) % 4)
            g = json.loads(base64.urlsafe_b64decode(q)).get('claim') or ''
        m = re.search(r'[ABC]', str(g))
        return m.group(0) if m else ''
    except Exception:
        return ''


def _cgok(c, whole):
    w = GRW(whole)
    g = _cg(c)
    return (not w) or (not g) or g == w
"""
    compile(s, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    shutil.copy(p, 'state/shop_a2a_v30_bak_rexp_claim.py')
    open(p + '.tmp', 'w', encoding='utf-8').write(s)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
