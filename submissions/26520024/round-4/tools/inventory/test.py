def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'ok' in res
