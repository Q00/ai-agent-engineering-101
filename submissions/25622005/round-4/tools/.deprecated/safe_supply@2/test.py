def test(run,kit):
 assert run({},kit).get('error')=='invalid sku'
 assert run({'skus':['']},kit).get('error')=='invalid sku'
 assert run({'skus':['x']*11},kit).get('error')=='invalid sku'
