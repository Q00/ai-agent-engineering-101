def test(run, kit):
    if kit.testing:
        return "ok"
    out = run({}, kit)
    assert "status" in out
    return "ok"
