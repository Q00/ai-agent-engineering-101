def test(run,kit):
 r=run({},kit)
 assert r['safe'] and not r['expensive'] and not r['cap'] and not r['totalcap'] and not r['unknown']
