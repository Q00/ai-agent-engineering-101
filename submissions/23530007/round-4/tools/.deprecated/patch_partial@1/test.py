def test(run, kit):
    r = run({'apply': False}, kit)
    assert 'ok' in r
