def test(run,kit):
 r=run({'skus':['BAD']},kit); assert 'results' in r or 'error' in r
