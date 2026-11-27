def run(args, kit):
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
