def test(run,kit):
 r=run({},kit); assert isinstance(r,dict) and ('locks' in r or 'locks_error' in r)
