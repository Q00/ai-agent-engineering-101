def test(run,kit):
 r=run({},kit); assert r.get('ok'),r; assert r.get('minimum_profit',0)>=300; assert r.get('minimum_profit',0)<100000