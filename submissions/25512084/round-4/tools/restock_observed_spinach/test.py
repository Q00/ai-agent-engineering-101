def test(run,kit):
 assert kit.testing
 r=run({},kit)
 assert isinstance(r,dict)
 assert r.get('purchased') is not True
