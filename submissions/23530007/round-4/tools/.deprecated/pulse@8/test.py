def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict) and 'target' in r and 'plan' in r, r
