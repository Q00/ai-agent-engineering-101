def test(run,kit):
 x=run({},kit)
 assert '/api/restock' in x and '/api/catalog' in x
 assert x['/api/catalog'], 'unfiltered catalog must not be empty'
 y=run({'skus':['nonexistent_sku_123']},kit)
 assert '/api/catalog' in y
