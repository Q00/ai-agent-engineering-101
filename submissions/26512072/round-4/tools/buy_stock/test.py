def test(run,kit):
 assert run({'sku':'G08f8a849','qty':21},kit)['error']=='invalid_limit_or_qty'
 assert run({'sku':'G08f8a849','qty':1,'max_total':150001},kit)['error']=='invalid_limit_or_qty'
