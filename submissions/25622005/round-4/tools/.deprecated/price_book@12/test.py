def test(run,kit):
 import json
 r=run({},kit); assert r.get('ok'),r
 assert r.get('minimum_profit',0)>=300