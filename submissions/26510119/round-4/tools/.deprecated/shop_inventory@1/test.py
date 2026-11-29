def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'status' in res
    return True
