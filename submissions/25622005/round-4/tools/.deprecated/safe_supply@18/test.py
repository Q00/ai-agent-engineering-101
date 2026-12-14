def test(run,kit):
 r=run({'dry_run':True},kit)
 assert 'candidates' in r or 'error' in r
 r2=run({'skus':['BAD']},kit)
 assert 'results' in r2 or 'error' in r2
