def test(run, kit):
    r = run({}, kit)
    assert 'open' in r
