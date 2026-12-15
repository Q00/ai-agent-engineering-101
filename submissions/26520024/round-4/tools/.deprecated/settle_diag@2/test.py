def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict) and 'ok' in r
