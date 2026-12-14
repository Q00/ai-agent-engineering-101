def test(run, kit):
    assert run({}, kit) == {"ok": True, "read": 0, "cached": 0}
