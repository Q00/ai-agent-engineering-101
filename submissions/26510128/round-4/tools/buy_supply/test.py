def test(run,kit):
    x=run({'quote':'q','to':'0x0','wei':'1','data':'0x','sku':'G','qty':1},kit)
    assert x.get('error') is None or x.get('status') in (200,201,400,402)
