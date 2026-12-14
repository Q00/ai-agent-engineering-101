def test(run, kit):
    r = run({"dry": True}, kit)
    assert isinstance(r, dict) and "posted" in r
