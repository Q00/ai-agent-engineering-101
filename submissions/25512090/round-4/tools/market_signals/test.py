def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert 'catalog' in out or 'error' in out
    return True
