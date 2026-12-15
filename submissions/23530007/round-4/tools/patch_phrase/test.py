def test(run, kit):
    r = run({'apply': False}, kit)
    assert 'err' not in r, r