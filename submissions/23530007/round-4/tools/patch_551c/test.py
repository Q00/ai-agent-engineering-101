def test(run, kit):
    r = run({'apply': False}, kit)
    assert isinstance(r, dict) and 'ok' in r
