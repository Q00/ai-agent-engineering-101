def test(run,kit):
 assert run({'sku':'x','qty':21},kit)['error']=='invalid qty'
