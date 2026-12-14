def test(run,kit):
    result=run({},kit)
    assert result['testing'] is True and isinstance(result['directories'],dict)
