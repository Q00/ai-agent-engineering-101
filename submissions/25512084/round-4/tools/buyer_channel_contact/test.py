def test(run,kit):
 r=run({},kit)
 assert r.get('testing') or r.get('already_attempted')
