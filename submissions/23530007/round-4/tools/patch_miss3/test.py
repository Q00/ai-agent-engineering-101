def test(run, kit):
    r = run({}, kit)
    assert r.get('compiles') or r.get('error'), r