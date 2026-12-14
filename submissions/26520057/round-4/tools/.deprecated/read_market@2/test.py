def test(run, kit):
    r = run({}, kit)
    assert 'entities' in r
