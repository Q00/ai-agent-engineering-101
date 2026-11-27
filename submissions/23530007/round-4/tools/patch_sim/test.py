def test(run, kit):
    r = run({}, kit)
    assert 'ok' in r or 'applied' in r, r
