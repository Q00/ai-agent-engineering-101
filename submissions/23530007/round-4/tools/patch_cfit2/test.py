def test(run, kit):
    r = run({}, kit)
    assert 'ok' in r, r