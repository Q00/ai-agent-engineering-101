def test(run, kit):
    x=run({'sku':'Gtest','qty':1},kit)
    assert x.get('error') or x.get('status') in (402,400,404,429)
