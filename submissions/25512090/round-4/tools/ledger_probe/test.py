def test(run, kit):
    r = run({'units': ['u-94157101fd2b']}, kit)
    assert isinstance(r, dict)
    assert 'matches' in r
    return True
