def test(run,kit):
 r=run({'after':1795867200},kit); assert isinstance(r,dict) and 'missing' in r and 'wrong' in r
