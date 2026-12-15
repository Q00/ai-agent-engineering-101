def test(run,kit):
 if not kit.testing: return
 assert run({'sku':'G00b8acf0','qty':1},kit) is not None
