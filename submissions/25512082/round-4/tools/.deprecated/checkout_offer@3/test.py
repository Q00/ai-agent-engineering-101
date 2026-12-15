def test(run,kit):
 assert run({'sku':'x','grade':'B','price':0,'min_profit':0},kit)['error']=='invalid price, profit or grade'
 assert run({'sku':'x','grade':'D','price':1000,'min_profit':0},kit)['error']=='invalid price, profit or grade'