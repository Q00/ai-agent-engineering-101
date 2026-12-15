def test(run, kit):
    assert run({}, kit)["status"] == "not_run"
