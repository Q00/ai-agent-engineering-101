def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'units' in out or 'error' in out
    return True
