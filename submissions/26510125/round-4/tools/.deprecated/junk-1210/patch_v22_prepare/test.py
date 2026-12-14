def test(run, kit):
    assert run({}, kit)["ready"] is True
