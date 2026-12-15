def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('compiled') or r.get('already') or r.get('missing')