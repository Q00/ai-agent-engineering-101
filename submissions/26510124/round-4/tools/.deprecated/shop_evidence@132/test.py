def test(run,kit):
    result=run({'refresh':True},kit)
    assert result['status']=='ok'
    assert isinstance(result['errors'],list)
    assert isinstance(result['units'],int)
    assert isinstance(result['catalog'],int)
