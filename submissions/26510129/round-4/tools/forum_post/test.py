def test(run,kit):
 r=run({},kit)
 assert 'text' in r or r.get('reason')
