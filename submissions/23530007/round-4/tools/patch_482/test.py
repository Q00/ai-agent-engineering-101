def test(run, kit):
    r = run({}, kit)
    assert 'ok' in r or 'error' in r