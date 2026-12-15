def test(run, kit):
    r = run({'units': ['u-x'], 'after': 0}, kit)
    assert isinstance(r, dict)
    assert 'matches' in r
    return True
