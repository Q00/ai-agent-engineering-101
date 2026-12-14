def test(run, kit):
    assert run({}, kit)["status"] == "ready"
