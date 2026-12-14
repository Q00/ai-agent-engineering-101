def test(run,kit):
 r=run({},kit)
 assert 'total' in r and 'recent' in r
