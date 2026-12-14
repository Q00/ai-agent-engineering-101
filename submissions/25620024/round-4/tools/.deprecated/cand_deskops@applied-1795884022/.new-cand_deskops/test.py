def test(run, kit):
    result=run({},kit)
    assert result.get("status")=="ok"
    assert "clearance" in result
