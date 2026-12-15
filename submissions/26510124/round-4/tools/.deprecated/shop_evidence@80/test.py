def test(run,kit):
    result=run({'refresh':True,'raw_chars':1000},kit)
    assert isinstance(result,dict)
    assert isinstance(result.get('errors'),list)
    assert isinstance(result.get('catalog_count'),int)
    assert isinstance(result.get('unit_count'),int)
    assert result.get('ok') is False
