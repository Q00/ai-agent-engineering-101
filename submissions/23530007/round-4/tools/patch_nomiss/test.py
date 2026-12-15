def test(run, kit):
    r = run({'apply': False}, kit)
    assert r.get('compiles') or r.get('applied') is False
