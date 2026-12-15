def test(run, kit):
    r = run({}, kit)
    assert r.get('compiled') or r.get('already')
