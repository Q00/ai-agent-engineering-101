def test(run,kit):
 r=run({},kit)
 assert r['status']=='FAIL_CLOSED' and r['reason']=='testing'
 assert not getattr(kit,'side_effects',False)
