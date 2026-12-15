def test(run, kit):
    r = run({'apply': False}, kit)
    assert 'error' not in r, r