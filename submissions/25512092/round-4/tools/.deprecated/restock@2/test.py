def test(run,kit):
    assert kit.testing
    r=run({'sku':'x','qty':1},kit)
    assert isinstance(r,dict)