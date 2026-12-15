def test(run, kit):
    r = run({}, kit)
    assert 'error' not in r, r