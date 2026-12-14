def test(run, kit):
    assert not run({"op":"invalid"}, kit)["ok"]
    out = run({"op":"post"}, kit)
    assert out["ok"] and out["simulated"]
