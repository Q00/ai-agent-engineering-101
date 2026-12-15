def test(run, kit):
    r = run({}, kit)
    assert 'units' in r
