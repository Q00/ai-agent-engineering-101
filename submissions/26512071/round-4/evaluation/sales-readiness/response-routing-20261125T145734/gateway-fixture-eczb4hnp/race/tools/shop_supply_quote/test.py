def test(run, kit):
    x=run({'sku':'G000f6cda','qty':1},kit)
    assert isinstance(x,dict)
    assert 'status' in x
