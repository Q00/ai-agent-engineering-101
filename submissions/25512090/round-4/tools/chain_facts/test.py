def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert ('status' in out) or ('error' in out)
    return True
