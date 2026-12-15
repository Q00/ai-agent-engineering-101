def test(run, kit):
    result = run({}, kit)
    assert result.get("ok") is True
    assert result.get("testing") is True
