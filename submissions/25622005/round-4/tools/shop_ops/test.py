def test(run, kit):
    x=run({'op':'catalog'},kit)
    assert isinstance(x,(dict,list))
    y=run({'op':'supply','sku':'test','qty':6},kit)
    assert y.get('error')
