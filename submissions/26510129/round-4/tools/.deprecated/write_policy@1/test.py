def test(run,kit):
    result=run({},kit)
    assert result['written']>=0
