def test(run, kit):
    assert 'error' in run({'sku':'x','qty':21},kit)
