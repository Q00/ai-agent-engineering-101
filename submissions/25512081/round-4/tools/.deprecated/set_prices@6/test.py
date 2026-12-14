def test(run, kit):
    r = run({"median": {"TESTSKU": 12300}}, kit)
    assert r["ok"] is True
    assert r["prices"]["median"]["TESTSKU"] == 12300
    r2 = run({"median": {"TESTSKU": None}}, kit)
    assert "TESTSKU" not in r2["prices"]["median"]
    return True
