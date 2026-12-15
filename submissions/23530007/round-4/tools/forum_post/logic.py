def run(args, kit):
    ns = {}
    for n in ('a2a_state', 'a2a_price', 'a2a_match', 'a2a_forum'):
        exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
    units = ns['st_inventory'](kit).get('units', []) if not kit.testing else []
    if kit.testing:
        return {'ok': callable(ns.get('fo_tick'))}
    return ns['fo_tick'](kit, units, bool((args or {}).get('force')), 8.0)
