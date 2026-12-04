def test(run,kit):
 r=run({},kit)
 print(r)
 assert r['ok'],r
 assert r['restart_status']=='UNKNOWN' and r['retry']=='blocked'
