def test(run,kit):
    assert isinstance(run({'action':'scan','quote_only':True},kit),dict)
