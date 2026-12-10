def test(run,kit):
 x=run({'sku':'G00b8acf0','qty':1},kit)
 assert isinstance(x,dict)
