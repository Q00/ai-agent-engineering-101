def test(run,kit):
 r=run({},kit)
 assert r['status'] in ('missing','invalid','present')
 assert 'jwt' not in str(r).lower()
