def test(run,kit):
 r=run({},kit)
 assert 'now' in r and isinstance(r['files'],dict)
