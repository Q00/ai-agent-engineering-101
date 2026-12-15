def test(run, kit):
    r = run({}, kit)
    assert r.get("defer") is True, r
    return True
