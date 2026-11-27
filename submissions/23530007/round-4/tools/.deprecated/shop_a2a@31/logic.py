def run(args, kit):
    try:
        ni = {}
        exec(open('tools/a2a_info/logic.py', encoding='utf-8').read(), ni)
        r = ni['in_handle'](args, kit)
        if r is not None:
            return r
    except Exception:
        pass
    ns = {'__name__': 'shop_a2a_v30'}
    exec(open('state/shop_a2a_v30.py', encoding='utf-8').read(), ns)
    return ns['run'](args, kit)
