def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict)
    assert ('card' in out) or ('error' in out)
    return True
