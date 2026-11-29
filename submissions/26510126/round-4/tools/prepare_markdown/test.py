def test(run,kit):
    result=run({},kit)
    assert result['ok'] and len(result['files'])==2 and result['written'] is False
