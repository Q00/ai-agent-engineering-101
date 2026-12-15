def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'wei' in out or 'error' in out
    return True
