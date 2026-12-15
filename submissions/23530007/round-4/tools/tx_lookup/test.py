def test(run, kit):
    r = run({'tx': 'bad'}, kit)
    assert 'error' in r
