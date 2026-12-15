def test(run, kit):
    r = run({'n': 5}, kit)
    assert 'total' in r and 'entries' in r
