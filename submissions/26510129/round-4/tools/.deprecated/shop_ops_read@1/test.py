def test(run,kit):
 x=run({},kit); assert '/api/inventory' in x and '/api/catalog' in x
