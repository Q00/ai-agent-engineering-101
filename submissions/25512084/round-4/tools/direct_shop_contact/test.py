def test(run,kit):
 r=run({},kit)
 assert r.get('test') or r.get('reason')=='already_attempted'
