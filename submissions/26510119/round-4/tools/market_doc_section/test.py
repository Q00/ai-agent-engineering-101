def test(run, kit):
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'section' in res
    return True
