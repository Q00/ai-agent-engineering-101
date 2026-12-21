def test(run,kit):
 r=run({},kit)
 assert r['safe'] and not r['balance'] and not r['stock'] and not r['expired'] and not r['limit']