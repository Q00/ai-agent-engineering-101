def test(run,kit):
 r=run({'dry_run':True},kit); assert isinstance(r,dict); assert 'purchases' in r or 'candidates' in r or 'error' in r