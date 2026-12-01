def test(run,kit):
 r=run({},kit); assert r['before']>0 and r['after']>0