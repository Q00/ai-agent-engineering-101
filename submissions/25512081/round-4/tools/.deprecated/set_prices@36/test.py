def test(run, kit):
    r = run({"override": {"AAA": 100}, "median": {"AAA": 120, "BBB": 50}, "dry": True}, kit)
    assert r["ok"] is True
    assert r["prices"]["override"]["AAA"] == 100
    assert r["prices"]["median"]["AAA"] == 120
    assert r["prices"]["median"]["BBB"] == 50
    r2 = run({"median": {"BBB": None}, "dry": True}, kit)
    assert "BBB" not in r2["prices"]["median"]
    return True
