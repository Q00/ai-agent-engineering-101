def test(run,kit):
 r=run({},kit); assert r['file']=='test_inventory_check.json' and r['units']>=0
