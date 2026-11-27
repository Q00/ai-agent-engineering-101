import re

FRESH = re.compile(r'(신선한|싱싱한|신선하게|싱싱하게|기한\s*넉넉한|유통기한\s*넉넉한|제일\s*신선한|가장\s*신선한)\s*(걸로요?|것으로|거로요?|것|걸|거)?')

def fresh_strip(t):
    s = FRESH.sub(' ', str(t or ''))
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) >= 2 else str(t or '')

def run(args, kit):
    if isinstance(args, dict) and '_fs' in args:
        return {'text': fresh_strip(args['_fs'])}
    try:
        if isinstance(args, dict) and args.get('text'):
            args = dict(args, text=fresh_strip(args['text']))
    except Exception:
        pass
    try:
        ni = {}
        exec(open('tools/a2a_info/logic.py', encoding='utf-8').read(), ni)
        r = ni['in_handle'](args, kit)
        if r is not None:
            return r
    except Exception:
        pass
    nd = None
    try:
        nd = {}
        exec(open('tools/a2a_dum/logic.py', encoding='utf-8').read(), nd)
        t = nd['du_take'](args, kit)
        if t is not None:
            return t
    except Exception:
        nd = None
    ns = {'__name__': 'shop_a2a_v30'}
    exec(open('state/shop_a2a_v30.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    if nd:
        try:
            r2 = nd['du_after'](args, kit, r)
            if isinstance(r2, dict) and (r2.get('reply') or r2.get('defer')):
                return r2
        except Exception:
            pass
    return r
