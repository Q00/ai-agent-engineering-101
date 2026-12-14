def test(run, kit):
    assert kit.testing
    result=run({},kit)
    assert result.get('ok') is True
