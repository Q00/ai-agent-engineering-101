def test(run,kit):
 x=run({'hours':1},kit)
 assert 'top' in x and 'own' in x and 'rows' in x and 'samples' in x
