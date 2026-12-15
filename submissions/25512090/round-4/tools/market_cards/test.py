def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'directory' in out or 'error' in out
    return True
