def test(run, kit):
    assert 'ok' in run({'apply': False}, kit)
