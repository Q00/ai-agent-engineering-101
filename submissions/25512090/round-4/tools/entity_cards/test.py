def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'orders' in out or 'error' in out
    return True
