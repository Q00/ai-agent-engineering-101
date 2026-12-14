def test(run, kit):
    assert not run({"op": "invalid"}, kit)["ok"]
    result = run({"op": "post"}, kit)
    assert result["ok"] and result["simulated"]
