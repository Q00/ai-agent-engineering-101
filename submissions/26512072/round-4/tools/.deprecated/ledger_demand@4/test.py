def test(run,kit):
 x=run({'hours':3},kit)
 assert 'top' in x and 'own' in x
