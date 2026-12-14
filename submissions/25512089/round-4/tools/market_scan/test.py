def test(run, kit):
    result=run({},kit)
    assert isinstance(result,dict)
    assert "products" in result or "errors" in result
