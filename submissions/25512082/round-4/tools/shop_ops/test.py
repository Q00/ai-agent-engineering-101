def test(run,kit):
 assert run({'op':'buy','sku':'x','qty':0,'max_total':10},kit)['error']=='invalid limit or quantity'
