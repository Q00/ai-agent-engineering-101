def test(run,kit):
 assert run({'sku':'x','price':0,'min_profit':0},kit)['error']=='invalid price or profit'
