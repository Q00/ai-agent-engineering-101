def test(run,kit):
 x=run({},kit); assert x['lines']>=1 and not x['errors']
