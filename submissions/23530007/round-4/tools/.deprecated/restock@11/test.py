def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert r.get("test") is True