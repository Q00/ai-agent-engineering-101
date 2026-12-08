def test(run,kit):
    assert kit.testing
    result=run({},kit)
    assert isinstance(result,dict)
    assert result.get('purchased') is not True
