def test(run, kit):
    r = run({"dry": True}, kit)
    assert isinstance(r, dict) and "checked" in r and isinstance(r["actions"], list)
