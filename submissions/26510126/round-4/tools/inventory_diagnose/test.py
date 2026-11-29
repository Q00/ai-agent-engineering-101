def test(run,kit):
 r=run({},kit); assert any(k.endswith('/api/inventory') for k in r)
