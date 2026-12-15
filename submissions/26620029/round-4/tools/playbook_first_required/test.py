def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
