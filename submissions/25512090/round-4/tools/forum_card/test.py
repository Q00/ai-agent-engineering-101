def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert 'status' in r or 'error' in r
    return True
