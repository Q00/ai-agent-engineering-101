def test(run,kit):
 r=run({},kit)
 assert r.get('error')=='invalid sku'
