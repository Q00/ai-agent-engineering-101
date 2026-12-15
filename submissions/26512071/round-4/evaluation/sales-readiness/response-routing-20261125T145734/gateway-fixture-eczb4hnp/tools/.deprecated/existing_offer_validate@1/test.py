def test(run,kit):
 assert kit.testing
 r=run({},kit)
 assert isinstance(r,dict)
 assert 'jwt' not in r and 'payload' not in r and 'unit' not in r
