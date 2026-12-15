def test(run, kit):
    r = run({'apply': False}, kit)
    for f in ['state/a2a_new_base.py', 'state/a2a_new_v7.py']:
        v = r[f]
        assert v.get('already') or v.get('lines'), r
    src = "x = {'currency': 'credits', 'iat': 1, 'warranty_hours': _wh(u)}"
    ns = {}
    exec(open('tools/patch_private/logic.py').read() if False else '', ns)
