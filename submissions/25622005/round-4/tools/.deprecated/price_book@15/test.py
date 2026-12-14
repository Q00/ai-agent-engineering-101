def test(run,kit):
 r=run({},kit); assert r.get('ok'),r; assert r.get('min_profit')==100