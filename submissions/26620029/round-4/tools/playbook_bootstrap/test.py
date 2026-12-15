def test(run, kit):
    out=run({}, kit)
    assert isinstance(out, dict)
    assert len(out) > 0
